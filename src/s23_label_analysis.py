"""RQ2-RQ4 on the coding sample with codebook v2.0 labels (AGENTS.md Sec. 7.2, Step 7).

Inputs:
- labels/sample_frame.csv (s08): the 747 coded specs (374 fossil, 373 edited), at most 3 per repository and group;
- the four cb3 runs of s11 (RUNS below; together one LLM label per sample spec);
- the human v2 labels of both coders on W001-W060 (labels/v2_test/coding_sheet_{N,T}.csv; not resolved);
- labels/auto_features.csv (s09: purpose_status), data/derived/living_features.parquet (s13) and
  data/derived/sample_history.csv (s17: code drift).

Which labels (team decisions of 2026-12-06, labels/llm/README.md):
- implementation_extent and body_completeness: the human labels where they exist (W001-W060), the LLM label for the
  other 687 specs. The two coders' labels are not resolved, so there are two versions: "N" (Coder 1 on W001-W060)
  and "T" (Coder 2 on W001-W060). A conclusion holds only if it holds in both. "llm" (the LLM label for all 747) is reported
  for comparison. body_completeness is outside the LLM criterion (C1-C4 cover the two extents only): its kappa is
  undefined because nearly every spec is `complete`; raw agreement and AC1 are reported instead (s22, s11).
- requirements_extent: the LLM did not meet the criterion. Main result from the 60 human-labelled specs only
  ("human_N", "human_T"). Sensitivity analysis, a deviation from the plan: the same with the LLM labels of the
  other specs added ("N_plus_llm", "T_plus_llm") and with the LLM label for all 747 ("llm").

Per field and version:
- share of each level within fossils and within edited specs: Wilson 95% CI (specs as independent draws) and a
  percentile cluster-bootstrap CI over repositories (B, fixed seed), as specs of one repository are not independent;
- fossil vs edited: chi-square on group x level and Cramer's V (bootstrap CI over repositories); with 60 specs some
  expected counts are below 5, so a permutation p-value (group labels shuffled over specs, N_PERM) is given too;
  levels are ordered, so also Mann-Whitney U with the rank-biserial correlation (positive = fossils higher);
- a few descriptive binary shares (e.g. implementation `none`, i.e. no implementation detail at all).
Conclusion of one comparison, fixed before the first run (2026-12-07): (1) direction, the sign of the rank-biserial
correlation; (2) significance, permutation p < ALPHA; (3) size band of Cramer's V (df* = 1 for every table here):
negligible < 0.1, small < 0.3, medium < 0.5, large otherwise. The requirements_extent sensitivity analysis "changes
the conclusion" for a coder if any of the three differs between human_<coder> and <coder>_plus_llm.
(This merges the former s23_v2_extents.py, which ran the same fossil-vs-edited comparison on the two extents with a
bootstrap stratified by group; its point estimates were identical, its p_perm and CIs differed in the third decimal.)
Crosstabs (implementation_extent and body_completeness, versions N, T and llm): label level x automatic feature
(creator, bulk class, created by an archive commit, repository still active, code drift), chi-square and V, over
the whole sample and within each group. These are exploratory: many tests, read V, not p.
"Complete except Purpose": fossils whose body is `complete` (every coded fossil holds the archive placeholder).

Writes labels/v2_labels.csv (one row per sample spec: LLM and human labels, group, run), section "labels_v2" of
results/numbers.json, results/tables/labels_v2.csv (shares and test per field, version and level) and
results/figures/labels_extent.pdf/.png. Labels are only read here, never changed.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, mannwhitneyu
from statsmodels.stats.proportion import proportion_confint

from common import DERIVED, FIGURES, RESULTS, ROOT, update_numbers
from s17_sample_history import LAG_DAYS, MIN_AGE_DAYS

LABELS = ROOT / "labels"
RUNS_DIR = LABELS / "llm" / "runs"
# the cb3 run of each split (GLM-5.3, effort high); together they cover the 747 sample specs once
RUNS = {
    "v2_trial": "v2_trial_cb3_zai_glm-5.3_effort-high_20261206T045415Z",
    "v2_test": "v2_test_cb3_zai_glm-5.3_effort-high_20261206T053027Z",
    "v2_rest": "v2_rest_cb3_zai_glm-5.3_effort-high_20261206T070601Z",
    "v2_pilot_double": "v2_pilot_double_cb3_zai_glm-5.3_effort-high_20261206T230800Z",
}
CODERS = ("N", "T")
EXTENT = ["none", "incidental", "substantial", "dominant"]
COMPLETENESS = ["complete", "skeletal", "near_empty"]
FIELDS = {"implementation_extent": EXTENT, "requirements_extent": EXTENT, "body_completeness": COMPLETENESS}
VERSIONS = {"implementation_extent": ["N", "T", "llm"], "body_completeness": ["N", "T", "llm"],
            "requirements_extent": ["human_N", "human_T", "N_plus_llm", "T_plus_llm", "llm"]}
MAIN = {"implementation_extent": ["N", "T"], "body_completeness": ["N", "T"],
        "requirements_extent": ["human_N", "human_T"]}
BINARY = {"implementation_extent": {"none": ["none"], "substantial_plus": ["substantial", "dominant"]},
          "requirements_extent": {"dominant": ["dominant"]},
          "body_completeness": {"complete": ["complete"]}}
GROUPS = ("fossil", "edited")
FEATURES = ["creator", "bulk_class", "created_in_archive_commit", "repo_active", "drift"]
B, N_PERM, SEED = 2000, 10000, 20261207
ALPHA = 0.05
SENSITIVITY = {c: (f"human_{c}", f"{c}_plus_llm") for c in CODERS}   # requirements_extent: main -> sensitivity

INK, INK2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#ffffff"
# one hue (the project's series color #2a78d6), light -> dark for the ordered levels
SEQ = {"none": "#d6e4f7", "incidental": "#93bbec", "substantial": "#2a78d6", "dominant": "#123f78"}


# ------------------------------------------------------------------------------------------------ labels

def norm(s):
    return s.astype("string").str.strip().str.lower()


def load_labels():
    frame = pd.read_csv(LABELS / "sample_frame.csv", dtype=str).set_index("item_id")
    maps = {"v2_trial": pd.read_csv(LABELS / "v2_trial" / "selection.csv", dtype=str)
            .set_index("trial_id").frame_item_id,
            "v2_test": pd.read_csv(LABELS / "v2_test" / "selection.csv", dtype=str)
            .set_index("test_id").frame_item_id}
    parts = []
    for split, run in RUNS.items():
        d = pd.read_csv(RUNS_DIR / run / "labels.csv", dtype=str)
        if (d.status != "ok").any():
            raise SystemExit(f"{run}: items without an ok label: {d.item_id[d.status != 'ok'].tolist()}")
        d["label_id"] = d.item_id
        d["item_id"] = d.item_id.map(maps[split]) if split in maps else d.item_id
        d["llm_run"] = run
        parts.append(d)
    llm = pd.concat(parts, ignore_index=True)
    if llm.item_id.isna().any() or llm.item_id.duplicated().any() or set(llm.item_id) != set(frame.index):
        raise SystemExit("the cb3 runs do not cover the sample frame exactly once")
    llm = llm.set_index("item_id")
    out = frame[["group", "split", "repo_name", "file_url_sha16", "age_days"]].join(llm[["label_id", "llm_run"]])
    out["llm_is_spec"] = norm(llm.is_spec)
    for f in FIELDS:
        out[f"llm_{f}"] = norm(llm[f])
    sel = pd.read_csv(LABELS / "v2_test" / "selection.csv", dtype=str).set_index("test_id")
    for c in CODERS:
        h = pd.read_csv(LABELS / "v2_test" / f"coding_sheet_{c}.csv", dtype=str).set_index("item_id")
        h.index = h.index.map(sel.frame_item_id)
        out[f"{c}_is_spec"] = norm(h.is_spec).reindex(out.index)
        for f in FIELDS:
            out[f"{c}_{f}"] = norm(h[f]).reindex(out.index)
    for f, levels in FIELDS.items():
        for col in [f"llm_{f}"] + [f"{c}_{f}" for c in CODERS]:
            bad = set(out[col].dropna()) - set(levels)
            if bad:
                raise SystemExit(f"{col}: unknown levels {bad}")
    return out


def version(df, field, v):
    """Label series of one version (NaN where the version has no label)."""
    llm = df[f"llm_{field}"]
    if v == "llm":
        return llm
    if v.startswith("human_"):
        return df[f"{v[6:]}_{field}"]
    coder = v.split("_")[0]
    return df[f"{coder}_{field}"].fillna(llm)


# ------------------------------------------------------------------------------------------------ statistics

def wilson(k, n):
    lo, hi = proportion_confint(k, n, alpha=0.05, method="wilson")
    return {"k": int(k), "n": int(n), "p": k / n if n else None, "ci_lo": float(lo), "ci_hi": float(hi)}


def cramers_v(t):
    t = t[:, t.sum(axis=0) > 0]
    t = t[t.sum(axis=1) > 0]
    if min(t.shape) < 2:
        return None, None, None
    chi2, p, _, _ = chi2_contingency(t, correction=False)
    return float(chi2), float(p), float(np.sqrt(chi2 / (t.sum() * (min(t.shape) - 1))))


def compare(df, labels, levels, rng):
    """Fossil vs edited on one label series."""
    d = df.assign(lab=labels)[labels.notna()]
    g = d.group.map({g: i for i, g in enumerate(GROUPS)}).to_numpy()
    lv = d.lab.map({x: i for i, x in enumerate(levels)}).to_numpy()
    L = len(levels)
    table = np.zeros((2, L), int)
    np.add.at(table, (g, lv), 1)
    # per-repository counts, for the cluster bootstrap
    repos, r = np.unique(d.repo_name.to_numpy(), return_inverse=True)
    per_repo = np.zeros((len(repos), 2, L))
    np.add.at(per_repo, (r, g, lv), 1)
    w = rng.multinomial(len(repos), np.full(len(repos), 1 / len(repos)), size=B)
    boot = np.tensordot(w, per_repo, axes=1)                     # B x 2 x L
    with np.errstate(invalid="ignore", divide="ignore"):
        boot_share = boot / boot.sum(axis=2, keepdims=True)
    boot_v = [cramers_v(t)[2] for t in boot]
    boot_v = np.array([x for x in boot_v if x is not None])
    out = {"n": {gr: int(table[i].sum()) for i, gr in enumerate(GROUPS)}, "repos": int(len(repos)), "shares": {}}
    for i, gr in enumerate(GROUPS):
        out["shares"][gr] = {}
        for j, x in enumerate(levels):
            s = wilson(table[i, j], table[i].sum())
            s["boot_lo"], s["boot_hi"] = (float(np.nanpercentile(boot_share[:, i, j], q)) for q in (2.5, 97.5))
            out["shares"][gr][x] = s
    chi2, p, v = cramers_v(table)
    perm = []
    if chi2 is not None:
        for _ in range(N_PERM):
            t = np.zeros((2, L), int)
            np.add.at(t, (rng.permutation(g), lv), 1)
            perm.append(cramers_v(t)[0])
    a, b = lv[g == 0], lv[g == 1]
    u, p_mw = mannwhitneyu(a, b, alternative="two-sided")
    out["test"] = {"chi2": chi2, "p_value": p, "cramers_v": v,
                   "p_perm": None if chi2 is None else float((1 + sum(x >= chi2 - 1e-12 for x in perm)) / (1 + N_PERM)),
                   "v_boot_lo": float(np.percentile(boot_v, 2.5)) if len(boot_v) else None,
                   "v_boot_hi": float(np.percentile(boot_v, 97.5)) if len(boot_v) else None,
                   "levels_used": [x for j, x in enumerate(levels) if table[:, j].sum() > 0],
                   "min_expected": None if chi2 is None else float(chi2_contingency(
                       table[:, table.sum(axis=0) > 0], correction=False)[3].min()),
                   "mann_whitney_p": float(p_mw), "rank_biserial": float(2 * u / (len(a) * len(b)) - 1)}
    out["conclusion"] = conclusion(out["test"])
    return out


def band(v):
    return "negligible" if v < 0.1 else "small" if v < 0.3 else "medium" if v < 0.5 else "large"


def conclusion(t):
    """The three parts of a fossil-vs-edited conclusion, fixed before the first run (module docstring)."""
    rb, v, p = t["rank_biserial"], t["cramers_v"] or 0.0, t["p_perm"]
    return {"direction": "fossil higher" if rb > 0 else "edited higher" if rb < 0 else "none",
            "significant": p is not None and p < ALPHA, "v_band": band(v)}


def binaries(df, labels, field):
    d = df.assign(lab=labels)[labels.notna()]
    out = {}
    for name, members in BINARY[field].items():
        x = d.lab.isin(members)
        out[name] = {gr: wilson(int(x[d.group == gr].sum()), int((d.group == gr).sum())) for gr in GROUPS}
        t = np.array([[int(x[d.group == gr].sum()), int((~x)[d.group == gr].sum())] for gr in GROUPS])
        chi2, p, v = cramers_v(t)
        out[name]["test"] = {"chi2": chi2, "p_value": p, "cramers_v": v}
    return out


def features(df):
    lf = pd.read_parquet(DERIVED / "living_features.parquet",
                         columns=["file_url_sha16", "creator", "bulk_class", "created_in_archive_commit",
                                  "repo_active"]).set_index("file_url_sha16")
    f = df[["file_url_sha16"]].join(lf, on="file_url_sha16")
    f["creator"] = f.creator.where(f.creator.isin(["human", "agent"]))
    f["created_in_archive_commit"] = f.created_in_archive_commit.map({True: "yes", False: "no"})
    f["repo_active"] = f.repo_active.map({True: "yes", False: "no"})
    h = pd.read_csv(DERIVED / "sample_history.csv", dtype={"item_id": str}).set_index("item_id")
    ok = (h.status == "ok") & (h.age_days.astype(float) >= MIN_AGE_DAYS)
    # s17's main measure: a code commit more than LAG_DAYS days after creation, specs >= MIN_AGE_DAYS old only
    f["drift"] = pd.Series(np.where(ok, np.where(h.code_commits_after_lag > 0, "yes", "no"), None),
                           index=h.index).reindex(f.index)
    return f.drop(columns="file_url_sha16")


def crosstabs(df, feats, labels, levels):
    out = {}
    for feat in FEATURES:
        rec = {}
        for scope in ("all",) + GROUPS:
            d = df.assign(lab=labels, feat=feats[feat])
            d = d[d.lab.notna() & d.feat.notna() & ((d.group == scope) if scope != "all" else True)]
            t = pd.crosstab(d.feat, d.lab).reindex(columns=[x for x in levels if x in set(d.lab)], fill_value=0)
            chi2, p, v = cramers_v(t.to_numpy())
            rec[scope] = {"n": int(len(d)), "chi2": chi2, "p_value": p, "cramers_v": v,
                          "counts": {str(k): {c: int(t.at[k, c]) for c in t.columns} for k in t.index}}
        out[feat] = rec
    return out


# ------------------------------------------------------------------------------------------------ figure

def figure(res):
    plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.edgecolor": INK2,
                         "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2, "pdf.fonttype": 42})
    # top: Coder 1 / Coder 2 versions (keys N / T; human labels on W001-W060, LLM on the rest); bottom: human labels only
    panels = [("implementation_extent", ["N", "T"], "Implementation extent, all coded specs"),
              ("requirements_extent", ["human_N", "human_T"], "Requirements extent, human-labelled")]
    fig, axes = plt.subplots(2, 1, figsize=(3.4, 2.75), sharex=True)
    for ax, (field, versions, title) in zip(axes, panels):
        rows = [(gr, v) for gr in GROUPS for v in versions]
        for y, (gr, v) in enumerate(rows):
            r = res[field][v]
            left = 0.0
            for x in EXTENT:
                p = 100 * r["shares"][gr][x]["p"]
                ax.barh(y, p, left=left, height=0.62, color=SEQ[x], edgecolor=SURFACE, linewidth=1, zorder=2)
                if p >= 9:
                    ax.text(left + p / 2, y, f"{p:.0f}", ha="center", va="center", fontsize=6.5,
                            color=SURFACE if x in ("substantial", "dominant") else INK, zorder=3)
                left += p
        coder = lambda v: {"N": "1", "T": "2"}[v.split("_")[-1]]
        ax.set_yticks(range(len(rows)),
                      [f"{'Fossil' if gr == 'fossil' else 'Edited'}, Coder {coder(v)} (n={res[field][v]['n'][gr]})"
                       for gr, v in rows], fontsize=6.5)
        ax.invert_yaxis()
        ax.set_title(title, fontsize=7, color=INK, pad=3)
        ax.set_xlim(0, 100)
        ax.tick_params(length=0, labelsize=6.5)
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
    axes[-1].set_xlabel("Share of specs (%)", fontsize=7)
    handles = [plt.Rectangle((0, 0), 1, 1, color=SEQ[x]) for x in EXTENT]
    fig.legend(handles, EXTENT, loc="lower center", ncol=4, frameon=False, fontsize=6.5,
               bbox_to_anchor=(0.55, -0.01), handlelength=1.2, columnspacing=1.0)
    fig.tight_layout(rect=(0, 0.06, 1, 1), h_pad=0.6)
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES / "labels_extent.pdf", metadata={"CreationDate": None})
    fig.savefig(FIGURES / "labels_extent.png", dpi=200)
    plt.close(fig)


# ------------------------------------------------------------------------------------------------ main

def main():
    rng = np.random.default_rng(SEED)
    df = load_labels()
    feats = features(df)
    df.join(feats).to_csv(LABELS / "v2_labels.csv", index_label="item_id")

    res = {"definitions": {"runs": RUNS, "versions": VERSIONS, "main_versions": MAIN, "bootstrap_b": B,
                           "n_perm": N_PERM, "seed": SEED, "drift": {"lag_days": LAG_DAYS, "min_age_days": MIN_AGE_DAYS},
                           "features": FEATURES, "alpha": ALPHA,
                           "v_bands": "negligible <0.1, small <0.3, medium <0.5, large",
                           "requirements_sensitivity": SENSITIVITY},
           "n": {gr: int((df.group == gr).sum()) for gr in GROUPS},
           "is_spec_false": {src: int((df[f"{src}_is_spec"] == "false").sum()) for src in ("llm",) + CODERS}}
    for field, levels in FIELDS.items():
        res[field] = {}
        for v in VERSIONS[field]:
            lab = version(df, field, v)
            rec = compare(df, lab, levels, rng)
            rec["binary"] = binaries(df, lab, field)
            if field != "requirements_extent" and v in ("N", "T", "llm"):
                rec["crosstabs"] = crosstabs(df, feats, lab, levels)
            res[field][v] = rec
    fos = df.group == "fossil"
    tbd = pd.read_csv(LABELS / "auto_features.csv", dtype=str).set_index("item_id").purpose_status.reindex(df.index)
    res["fossil_archive_placeholder"] = wilson(int((tbd[fos] == "tbd_archive").sum()), int(fos.sum()))
    res["complete_except_purpose"] = {}
    for v in VERSIONS["body_completeness"]:
        lab = version(df, "body_completeness", v)
        k = int(((lab == "complete") & fos & (tbd == "tbd_archive")).sum())
        res["complete_except_purpose"][v] = wilson(k, int(fos.sum()))
    req = res["requirements_extent"]
    res["requirements_sensitivity_changes_conclusion"] = {}
    for c, (main_v, sens_v) in SENSITIVITY.items():
        ch = {k: req[main_v]["conclusion"][k] != req[sens_v]["conclusion"][k] for k in ("direction", "significant", "v_band")}
        res["requirements_sensitivity_changes_conclusion"][c] = {**ch, "any": any(ch.values())}
    update_numbers("labels_v2", res)
    figure(res)

    rows = []
    for field, levels in FIELDS.items():
        for v in VERSIONS[field]:
            r = res[field][v]
            t = r["test"]
            for x in levels:
                rows.append({"field": field, "version": v, "main": v in MAIN[field], "level": x,
                             **{f"n_{gr}": r["n"][gr] for gr in GROUPS},
                             **{f"share_{gr}": round(r["shares"][gr][x]["p"], 4) for gr in GROUPS},
                             "cramers_v": None if t["cramers_v"] is None else round(t["cramers_v"], 4),
                             "v_boot_lo": None if t["v_boot_lo"] is None else round(t["v_boot_lo"], 4),
                             "v_boot_hi": None if t["v_boot_hi"] is None else round(t["v_boot_hi"], 4),
                             "p_perm": None if t["p_perm"] is None else round(t["p_perm"], 4),
                             "rank_biserial": round(t["rank_biserial"], 4)})
    (RESULTS / "tables").mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(RESULTS / "tables" / "labels_v2.csv", index=False)

    pct = lambda s: f"{100 * s['p']:5.1f}% [{100 * s['ci_lo']:.1f}, {100 * s['ci_hi']:.1f}]"
    print("sample:", res["n"], "| is_spec false:", res["is_spec_false"])
    for field, levels in FIELDS.items():
        print(f"\n== {field}")
        for v in VERSIONS[field]:
            r = res[field][v]
            t = r["test"]
            print(f"  {v:<11} n {r['n']}  V {t['cramers_v']:.3f} [{t['v_boot_lo']:.3f}, {t['v_boot_hi']:.3f}] "
                  f"p {t['p_value']:.2g} p_perm {t['p_perm']:.2g} rank-biserial {t['rank_biserial']:+.3f} "
                  f"(min expected {t['min_expected']:.1f})")
            for gr in GROUPS:
                print(f"    {gr:<7} " + "  ".join(f"{x[:5]} {100 * r['shares'][gr][x]['p']:5.1f}" for x in levels))
    print("\nrequirements sensitivity changes the conclusion:", res["requirements_sensitivity_changes_conclusion"])
    print("\ncomplete except Purpose (fossils):", {v: pct(s) for v, s in res["complete_except_purpose"].items()})
    print("\ncrosstabs, implementation_extent version N (V: all / fossil / edited):")
    for feat, rec in res["implementation_extent"]["N"]["crosstabs"].items():
        print(f"  {feat:<26}" + "  ".join(f"{s}: {rec[s]['cramers_v']:.3f} (n {rec[s]['n']})"
                                         if rec[s]["cramers_v"] is not None else f"{s}: -" for s in rec))


if __name__ == "__main__":
    main()
