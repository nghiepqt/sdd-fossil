"""Fossil vs edited specs on the two extents of codebook v2.0 (RQ3/RQ4, sample part).

Sample: all 747 specs of the coding sample (374 fossil, 373 edited; labels/sample_frame.csv): the 517 `llm_only`
specs and the 230 pilot and double-coding specs, which have v2 LLM labels since the v2_pilot_double run (2026-12-06).
Their codebook v1 human labels are not pooled with v2 labels (labels/README.md). A first version of this script
(2026-12-07) used the 517 `llm_only` specs only.

Labels (team decision of 2026-12-06, labels/llm/README.md, "Use of the v2 LLM labels"):
- Human: W001-W060 (labels/v2_test/coding_sheet_N.csv, _T.csv). The 17 N-T disagreements are not resolved, so
  every analysis that uses human labels is run twice, once with N's labels and once with T's.
- LLM: GLM-5.3, prompt cb3, effort high. Runs v2_test (W001-W060), v2_trial (V01-V20), v2_rest (the other 437
  `llm_only` specs) and v2_pilot_double (P01-P30, D001-D200).

Analyses per extent (levels none < incidental < substantial < dominant):
- implementation_extent, main: human labels on W001-W060 plus LLM labels on the other 687 specs (n = 747).
- requirements_extent, main: human labels on W001-W060 only (n = 60).
- requirements_extent, sensitivity (a deviation from the plan): the main analysis repeated with the 687
  LLM-labelled specs added (n = 747).
- Both extents, LLM labels on all 747 specs: reported for reference only.

Statistics, fossil vs edited: share of each level per group (Wilson 95% CI); chi-square test on the 2 x 4 table
with a permutation p-value (group labels shuffled, N_PERM times; small cells at n = 60) and Cramer's V with a 95%
CI from a bootstrap over repositories, stratified by group (B = N_BOOT); Mann-Whitney U on the ordinal levels with
the rank-biserial correlation (positive = fossils rate higher).

Conclusion of one analysis, fixed before the first run (2026-12-07): (1) direction, the sign of the rank-biserial
correlation; (2) significance, permutation p < 0.05; (3) size band of Cramer's V (df* = 1): negligible < 0.1,
small < 0.3, medium < 0.5, large otherwise. The sensitivity analysis "changes the conclusion" for a coder if any of
the three differs from the main analysis with that coder's labels.

Writes section "v2_extents" of results/numbers.json and results/tables/v2_extents.csv. Labels are only read.
"""
import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, mannwhitneyu
from statsmodels.stats.proportion import proportion_confint

from common import RESULTS, ROOT, update_numbers

LABELS = ROOT / "labels"
RUNS = LABELS / "llm" / "runs"
LLM_RUNS = {"v2_test": "v2_test_cb3_zai_glm-5.3_effort-high_20261206T053027Z",
            "v2_trial": "v2_trial_cb3_zai_glm-5.3_effort-high_20261206T045415Z",
            "v2_rest": "v2_rest_cb3_zai_glm-5.3_effort-high_20261206T070601Z",
            "v2_pilot_double": "v2_pilot_double_cb3_zai_glm-5.3_effort-high_20261206T230800Z"}
EXTENTS = ("requirements_extent", "implementation_extent")
LEVELS = ["none", "incidental", "substantial", "dominant"]
GROUPS = ("fossil", "edited")
CODERS = ("N", "T")
SEED = 20261207
N_PERM, N_BOOT = 10000, 2000
ALPHA = 0.05


def load():
    """One row per sample spec: frame item_id, group, repo, human flag, LLM and N/T labels per extent."""
    frame = pd.read_csv(LABELS / "sample_frame.csv", dtype=str).set_index("item_id")[["group", "repo_name"]]

    to_frame = {}
    for split, col in (("v2_test", "test_id"), ("v2_trial", "trial_id")):
        sel = pd.read_csv(LABELS / split / "selection.csv", dtype=str)
        to_frame.update(dict(zip(sel[col], sel.frame_item_id)))

    llm = []
    for split, run in LLM_RUNS.items():
        d = pd.read_csv(RUNS / run / "labels.csv", dtype=str)
        if not (d.status == "ok").all():
            raise SystemExit(f"{run}: items not ok: {list(d.item_id[d.status != 'ok'])}")
        d["frame_id"] = d.item_id.map(to_frame) if split in ("v2_test", "v2_trial") else d.item_id
        llm.append(d.set_index("frame_id")[list(EXTENTS)].add_prefix("llm_"))
    llm = pd.concat(llm)
    if llm.index.duplicated().any() or set(llm.index) != set(frame.index):
        raise SystemExit("LLM labels do not cover the sample exactly once")
    df = frame.join(llm)

    df["human"] = False
    for c in CODERS:
        s = pd.read_csv(LABELS / "v2_test" / f"coding_sheet_{c}.csv", dtype=str, encoding="utf-8-sig")
        s = s[s.is_spec.str.strip().str.lower() == "true"]
        s["frame_id"] = s.item_id.map(to_frame)
        s = s.set_index("frame_id")
        for e in EXTENTS:
            df[f"{c}_{e}"] = s[e].str.strip().str.lower()
        df.loc[s.index, "human"] = True
    for col in [c for c in df if c.endswith("_extent")]:
        bad = df[col].dropna()[~df[col].dropna().isin(LEVELS)]
        if len(bad):
            raise SystemExit(f"{col}: invalid levels {bad.to_dict()}")
    sel = pd.read_csv(LABELS / "v2_test" / "selection.csv", dtype=str).set_index("frame_item_id")
    if not (sel.loc[df.index[df.human], "group"] == df.loc[df.human, "group"]).all():
        raise SystemExit("group mismatch between selection.csv and sample_frame.csv")
    return df


def wilson(k, n):
    lo, hi = proportion_confint(k, n, alpha=0.05, method="wilson")
    return {"k": int(k), "n": int(n), "p": k / n if n else None, "ci_lo": float(lo), "ci_hi": float(hi)}


def table(g, y):
    """2 x 4 counts from integer codes (g: 0 fossil / 1 edited, y: level index)."""
    return np.bincount(g * len(LEVELS) + y, minlength=2 * len(LEVELS)).reshape(2, len(LEVELS))


def chi2_v(t):
    t = t[:, t.sum(axis=0) > 0]
    if t.shape[1] < 2 or (t.sum(axis=1) == 0).any():
        return 0.0, 0.0
    chi2 = chi2_contingency(t, correction=False)[0]
    return float(chi2), float(np.sqrt(chi2 / t.sum()))


def band(v):
    return "negligible" if v < 0.1 else "small" if v < 0.3 else "medium" if v < 0.5 else "large"


def analyse(d, label_col):
    """Fossil vs edited on one label column of the frame `d`."""
    g = d.group.map({gr: i for i, gr in enumerate(GROUPS)}).to_numpy()
    y = d[label_col].map({lv: i for i, lv in enumerate(LEVELS)}).to_numpy()
    chi2, v = chi2_v(table(g, y))

    rng = np.random.default_rng(SEED)
    perm = np.array([chi2_v(table(rng.permutation(g), y))[0] for _ in range(N_PERM)])
    p_perm = float((1 + (perm >= chi2 - 1e-12).sum()) / (N_PERM + 1))

    # clusters = (group, repository); positions are row positions in d
    clusters = [np.flatnonzero((g == i) & (d.repo_name.to_numpy() == r))
                for i, gr in enumerate(GROUPS) for r in sorted(d.repo_name[d.group == gr].unique())]
    by_group = [[c for c in clusters if g[c[0]] == i] for i in range(len(GROUPS))]
    vs = []
    for _ in range(N_BOOT):
        idx = np.concatenate([cl[j] for cl in by_group for j in rng.integers(0, len(cl), len(cl))])
        vs.append(chi2_v(table(g[idx], y[idx]))[1])

    a, b = y[g == 0], y[g == 1]
    u, p_mw = mannwhitneyu(a, b, alternative="two-sided")
    rb = float(2 * u / (len(a) * len(b)) - 1)

    shares = {gr: {"n": int((g == i).sum()), **{lv: wilson(int(((g == i) & (y == j)).sum()), int((g == i).sum()))
                                                for j, lv in enumerate(LEVELS)}} for i, gr in enumerate(GROUPS)}
    return {"n": int(len(d)), "n_human": int(d.human.sum()), "shares": shares,
            "chi2": chi2, "p_perm": p_perm, "cramers_v": v,
            "cramers_v_ci": [float(np.percentile(vs, 2.5)), float(np.percentile(vs, 97.5))],
            "mann_whitney_p": float(p_mw), "rank_biserial": rb,
            "conclusion": {"direction": "fossil higher" if rb > 0 else "edited higher" if rb < 0 else "none",
                           "significant": p_perm < ALPHA, "v_band": band(v)}}


def main():
    df = load()
    for c in CODERS:
        for e in EXTENTS:   # human label where there is one, LLM label elsewhere
            df[f"mix{c}_{e}"] = df[f"{c}_{e}"].where(df.human, df[f"llm_{e}"])
    hum = df[df.human]

    runs = {
        "implementation_main": {c: analyse(df, f"mix{c}_implementation_extent") for c in CODERS},
        "requirements_main": {c: analyse(hum, f"{c}_requirements_extent") for c in CODERS},
        "requirements_sensitivity": {c: analyse(df, f"mix{c}_requirements_extent") for c in CODERS},
        "llm_only_reference": {e.split("_")[0]: analyse(df, f"llm_{e}") for e in EXTENTS},
    }
    changed = {c: {k: runs["requirements_main"][c]["conclusion"][k] != runs["requirements_sensitivity"][c]["conclusion"][k]
                   for k in ("direction", "significant", "v_band")} for c in CODERS}
    res = {"definitions": {"seed": SEED, "n_perm": N_PERM, "n_boot": N_BOOT, "alpha": ALPHA, "levels": LEVELS,
                           "llm_runs": LLM_RUNS, "v_bands": "negligible <0.1, small <0.3, medium <0.5, large"},
           "n": {gr: int((df.group == gr).sum()) for gr in GROUPS},
           "n_human": {gr: int((hum.group == gr).sum()) for gr in GROUPS},
           **runs,
           "requirements_sensitivity_changes_conclusion": {c: {**changed[c], "any": any(changed[c].values())}
                                                           for c in CODERS}}
    update_numbers("v2_extents", res)

    rows = []
    for name, by in runs.items():
        for key, r in by.items():
            for lv in LEVELS:
                rows.append({"analysis": name, "labels": key, "level": lv, "n": r["n"], "n_human": r["n_human"],
                             **{f"share_{gr}": round(r["shares"][gr][lv]["p"], 4) for gr in GROUPS},
                             "cramers_v": round(r["cramers_v"], 4), "p_perm": round(r["p_perm"], 4),
                             "rank_biserial": round(r["rank_biserial"], 4)})
    (RESULTS / "tables").mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(RESULTS / "tables" / "v2_extents.csv", index=False)

    print("sample:", res["n"], "human-labelled:", res["n_human"])
    for name, by in runs.items():
        for key, r in by.items():
            sh = "  ".join(f"{lv[:4]} {100 * r['shares']['fossil'][lv]['p']:4.0f}|{100 * r['shares']['edited'][lv]['p']:<3.0f}"
                           for lv in LEVELS)
            lo, hi = r["cramers_v_ci"]
            print(f"{name:<25}{key:<15} n {r['n']:>3}  V {r['cramers_v']:.3f} [{lo:.2f}, {hi:.2f}]  "
                  f"p_perm {r['p_perm']:.4f}  rb {r['rank_biserial']:+.3f}   fossil|edited %: {sh}")
    print("sensitivity changes the requirements conclusion:", res["requirements_sensitivity_changes_conclusion"])


if __name__ == "__main__":
    main()
