"""RQ4: how do maintained living specs (edited) and fossils differ? Automatic features only.

Input: data/derived/living_features.parquet (s13). Definitions: s13 and README.md ("Key definitions").

For each feature: share of each level within edited and fossil specs, chi-square test (edited vs fossil) and
Cramer's V as the effect size. With tens of thousands of specs every p-value is tiny, so V carries the result.
merge_only specs are reported as shares only (team decision of 2026-11-12). Baseline: the naive split into
never-revised (fossil + never_no_placeholder) vs revised (merge_only + edited) specs, same features.

Features (all fixed at creation unless noted):
- creator: human / agent (the 43 bot-created specs are left out of this feature);
- bulk_class: living specs created in the same commit (1, 2-4, 5-9, 10+);
- created_in_archive_commit: close to the fossil definition (the placeholder is written by the archive step);
- repo_active: repository pushed >= 30 days after creation (specs >= 30 days old only);
- size_class: lines of the spec AT THE SNAPSHOT, quartiles of all living specs (edits can change it);
- size_class_creation: lines of the spec's FIRST VERSION, binned with the same cutoffs as size_class. A fossil was
  never revised, so its first version is its snapshot; edited specs' first versions come from s26
  (data/derived/creation_size.csv, fetched from GitHub; specs whose fetch failed are left out of this feature).
  No naive baseline (merge_only specs were not fetched). Section "size_creation" adds fetch coverage, the s26
  validation check, medians, and the snapshot-size V on the same specs, so the two V differ only in the measure;
- repo_size_class: living specs in the repository, quartiles over all living specs;
- repo_authors: 1 vs 2+ authors of spec commits in the repository.

Robustness (V recomputed): specs >= 90 days old; at most CAP specs per repository and group (N_DRAWS random
draws with a fixed seed: median and range of V); the TOP_REPOS repositories with the most specs in the two
groups left out. Section "active_threshold": repo_active redefined with a push at least T days after creation,
for each T in ACTIVE_THRESHOLDS, on specs at least T days old (the oldest living spec is under one year old,
so T = 365 cannot be tested).

Writes section "rq4" of results/numbers.json, results/tables/rq4.csv and results/figures/rq4_effect_sizes.pdf/.png.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency

from common import DERIVED, FIGURES, RESULTS, update_numbers

SEED = 20261126
CAP, N_DRAWS, TOP_REPOS, OLD_DAYS = 3, 20, 10, 90
ACTIVE_THRESHOLDS = (30, 90, 180)   # days; 30 is the definition of s13
FEATURES = ("creator", "bulk_class", "created_in_archive_commit", "repo_active", "size_class",
            "size_class_creation", "repo_size_class", "repo_authors")
NO_NAIVE = {"size_class_creation"}
CREATION = DERIVED / "creation_size.csv"
LABELS = {"creator": "Created by an AI agent", "bulk_class": "Bulk creation", "created_in_archive_commit":
          "Created by an archive commit", "repo_active": "Repository still active", "size_class":
          "Spec size (snapshot)", "size_class_creation": "Spec size (creation)", "repo_size_class": "Repository size", "repo_authors": "Spec authors in repo"}
COLOR, INK, INK2, GRID = "#2a78d6", "#0b0b0b", "#52514e", "#e4e3df"
MARKERS = {"main": ("o", COLOR, "All specs"), "old": ("s", "#52514e", f"Specs ≥ {OLD_DAYS} d old"),
           "cap": ("^", "#8a8984", f"≤ {CAP} specs per repo"),
           "drop_top": ("D", "#b9b8b2", f"Without top {TOP_REPOS} repos")}


def quartile_bins(s, ref):
    q = ref.quantile([.25, .5, .75]).to_numpy()
    edges = [-np.inf, q[0], q[1], q[2], np.inf]
    labels = [f"< {q[0]:g}", f"{q[0]:g}–{q[1] - 1:g}", f"{q[1]:g}–{q[2] - 1:g}", f"≥ {q[2]:g}"]
    return pd.cut(s, edges, right=False, labels=labels).astype(str), labels


def prepare(df):
    df = df.copy()
    df["creator"] = df.creator.where(df.creator != "bot")
    df["created_in_archive_commit"] = df.created_in_archive_commit.map({True: "yes", False: "no"})
    df["repo_active"] = df.repo_active.map({True: "yes", False: "no"})
    df["size_class"], size_levels = quartile_bins(df.n_lines, df.n_lines)
    cr = pd.read_csv(CREATION, dtype={"file_url_sha16": str})
    cr = cr[(cr.role == "edited") & (cr.status == "ok")].set_index("file_url_sha16").n_lines_creation
    df["n_lines_creation"] = np.where(df.revisions == 0, df.n_lines, df.file_url_sha16.map(cr))
    df["size_class_creation"] = quartile_bins(df.n_lines_creation, df.n_lines)[0]
    df["size_class_creation"] = df.size_class_creation.where(df.n_lines_creation.notna())
    df["repo_size_class"], repo_levels = quartile_bins(df.repo_n_living, df.repo_n_living)
    df["repo_authors"] = np.where(df.repo_n_spec_authors >= 2, "2+", "1")
    levels = {"creator": ["human", "agent"], "bulk_class": ["1", "2-4", "5-9", "10+"],
              "created_in_archive_commit": ["no", "yes"], "repo_active": ["no", "yes"],
              "size_class": size_levels, "size_class_creation": size_levels, "repo_size_class": repo_levels, "repo_authors": ["1", "2+"]}
    return df, levels


def cramers_v(df, feature, a, b, col="group"):
    d = df[df[col].isin([a, b]) & df[feature].notna()]
    t = pd.crosstab(d[col], d[feature])
    if t.shape[0] < 2 or t.shape[1] < 2:
        return None
    chi2, p, dof, _ = chi2_contingency(t, correction=False)
    return {"chi2": float(chi2), "dof": int(dof), "p_value": float(p), "n": int(t.to_numpy().sum()),
            "cramers_v": float(np.sqrt(chi2 / (t.to_numpy().sum() * (min(t.shape) - 1))))}


def shares(df, feature, levels):
    out = {}
    for g in ("edited", "fossil", "merge_only"):
        x = df.loc[(df["group"] == g) & df[feature].notna(), feature]
        out[g] = {"n": int(len(x)), **{lv: float((x == lv).mean()) for lv in levels}}
    return out


def capped(df, rng):
    """At most CAP specs per repository and group, drawn at random."""
    keys = rng.random(len(df))
    d = df.assign(_k=keys).sort_values(["repo_name", "group", "_k"])
    return d[d.groupby(["repo_name", "group"]).cumcount() < CAP].drop(columns="_k")


def main():
    raw = pd.read_parquet(DERIVED / "living_features.parquet").sort_values("file_url_sha16", ignore_index=True)
    df, levels = prepare(raw)
    two = df[df["group"].isin(["edited", "fossil"])]
    df["naive"] = np.where(df.revisions > 0, "revised", "never_revised")
    old = df[df.age_days >= OLD_DAYS]
    vc = two.repo_name.value_counts()
    top = sorted(vc.index, key=lambda r: (-vc[r], r))[:TOP_REPOS]   # ties broken by name
    rng = np.random.default_rng(SEED)
    draws = [capped(two, rng) for _ in range(N_DRAWS)]

    res = {"definitions": {"seed": SEED, "cap_per_repo": CAP, "draws": N_DRAWS, "top_repos_left_out": TOP_REPOS,
                           "old_days": OLD_DAYS, "levels": levels},
           "n": {g: int((df["group"] == g).sum()) for g in ("edited", "fossil", "merge_only")},
           "features": {}}
    rows = []
    for f in FEATURES:
        main_v = cramers_v(df, f, "edited", "fossil")
        cap_vs = [cramers_v(d, f, "edited", "fossil")["cramers_v"] for d in draws]
        rec = {
            "shares": shares(df, f, levels[f]),
            "test": main_v,
            "naive_baseline": None if f in NO_NAIVE else cramers_v(df, f, "revised", "never_revised", col="naive"),
            "robust_old": cramers_v(old, f, "edited", "fossil"),
            "robust_cap": {"median": float(np.median(cap_vs)), "min": float(min(cap_vs)), "max": float(max(cap_vs))},
            "robust_drop_top": cramers_v(two[~two.repo_name.isin(top)], f, "edited", "fossil"),
        }
        res["features"][f] = rec
        for lv in levels[f]:
            rows.append({"feature": f, "level": lv,
                         **{f"share_{g}": round(rec["shares"][g][lv], 4) for g in ("edited", "fossil", "merge_only")},
                         "cramers_v": round(main_v["cramers_v"], 4),
                         "v_naive": None if rec["naive_baseline"] is None else round(rec["naive_baseline"]["cramers_v"], 4),
                         "v_age90": round(rec["robust_old"]["cramers_v"], 4),
                         "v_cap_median": round(rec["robust_cap"]["median"], 4),
                         "v_drop_top": round(rec["robust_drop_top"]["cramers_v"], 4)})
    res["size_creation"] = size_creation(raw, df, two)
    res["active_threshold"] = active_threshold(raw)
    update_numbers("rq4", res)
    (RESULTS / "tables").mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(RESULTS / "tables" / "rq4.csv", index=False)
    figure(res)

    print("groups:", res["n"])
    print(f"{'feature':<27}{'V':>7}{'naive':>8}{'>=90d':>8}{'cap3':>8}{'-top10':>8}   shares edited | fossil")
    for f, r in res["features"].items():
        sh = " ".join(f"{lv}:{100 * r['shares']['edited'][lv]:.0f}|{100 * r['shares']['fossil'][lv]:.0f}"
                      for lv in levels[f])
        naive = r["naive_baseline"]["cramers_v"] if r["naive_baseline"] else float("nan")
        print(f"{f:<27}{r['test']['cramers_v']:7.3f}{naive:8.3f}"
              f"{r['robust_old']['cramers_v']:8.3f}{r['robust_cap']['median']:8.3f}"
              f"{r['robust_drop_top']['cramers_v']:8.3f}   {sh}")
    print("size at creation:", {k: v for k, v in res["size_creation"].items() if k != "fetch_status"})


def active_threshold(raw):
    """Repository activity with a push at least T days after creation, on specs at least T days old."""
    out = {}
    for t in ACTIVE_THRESHOLDS:
        d = raw[raw.age_days >= t].copy()
        d["active_t"] = np.where(d.days_repo_push_after_creation >= t, "yes", "no")
        out[str(t)] = {"n": {g: int((d["group"] == g).sum()) for g in ("edited", "fossil", "merge_only")},
                       "share_yes": {g: float((d.loc[d["group"] == g, "active_t"] == "yes").mean())
                                     for g in ("edited", "fossil", "merge_only")},
                       "cramers_v": cramers_v(d, "active_t", "edited", "fossil")["cramers_v"]}
    return out


def size_creation(raw, df, two):
    """Fetch coverage, the s26 check on fossils, medians, and snapshot vs creation V on the same specs."""
    cr = pd.read_csv(CREATION, dtype={"file_url_sha16": str})
    ed = cr[cr.role == "edited"]
    val = cr[(cr.role == "validate") & (cr.status == "ok")].merge(
        raw[["file_url_sha16", "n_lines"]], on="file_url_sha16")
    both = two[two.size_class_creation.notna()]
    snap_same = cramers_v(both, "size_class", "edited", "fossil")
    ok_ed = two[(two["group"] == "edited") & two.n_lines_creation.notna()]
    miss_ed = two[(two["group"] == "edited") & two.n_lines_creation.isna()]
    med = lambda s: float(s.median())
    return {
        "fetch_status": ed.status.value_counts().to_dict(),
        "edited_fetched": {"k": int((ed.status == "ok").sum()), "n": int(len(ed))},
        "validation": {"n": int(len(val)), "n_lines_equal": int((val.n_lines_creation == val.n_lines).sum())},
        "median_lines": {"fossil": med(two.loc[two["group"] == "fossil", "n_lines"]),
                         "edited_creation": med(ok_ed.n_lines_creation), "edited_snapshot": med(ok_ed.n_lines),
                         "edited_not_fetched_snapshot": med(miss_ed.n_lines) if len(miss_ed) else None},
        "edited_grew": float((ok_ed.n_lines > ok_ed.n_lines_creation).mean()),
        "v_snapshot_same_specs": snap_same["cramers_v"],
        "v_creation": cramers_v(both, "size_class_creation", "edited", "fossil")["cramers_v"],
    }


def figure(res):
    feats = sorted(FEATURES, key=lambda f: res["features"][f]["test"]["cramers_v"], reverse=True)
    plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.edgecolor": INK2,
                         "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2, "pdf.fonttype": 42})
    fig, ax = plt.subplots(figsize=(3.4, 2.45))
    for i, f in enumerate(feats):
        r = res["features"][f]
        vals = {"main": r["test"]["cramers_v"], "old": r["robust_old"]["cramers_v"],
                "cap": r["robust_cap"]["median"], "drop_top": r["robust_drop_top"]["cramers_v"]}
        ax.plot([min(vals.values()), max(vals.values())], [i, i], color=GRID, linewidth=2.5, zorder=1,
                solid_capstyle="round")
        ax.plot([r["robust_cap"]["min"], r["robust_cap"]["max"]], [i, i], color=MARKERS["cap"][1], linewidth=0.8,
                zorder=2)
        for k in ("drop_top", "cap", "old", "main"):
            m, c, _ = MARKERS[k]
            ax.scatter(vals[k], i, marker=m, s=22 if k == "main" else 14, color=c, zorder=3,
                       edgecolors="white", linewidths=0.4)
    ax.set_yticks(range(len(feats)), [LABELS[f] for f in feats], fontsize=7)
    ax.tick_params(axis="y", length=0)
    ax.invert_yaxis()
    ax.set_xlim(0, None)
    ax.set_xlabel("Cramér's V, edited vs fossil specs")
    ax.xaxis.grid(True, color=GRID, linewidth=0.5, zorder=0)
    ax.spines[["top", "right"]].set_visible(False)
    handles = [plt.Line2D([], [], marker=m, linestyle="", color=c, markersize=4 if k != "main" else 5)
               for k, (m, c, _) in MARKERS.items()]
    fig.legend(handles, [MARKERS[k][2] for k in MARKERS], loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=2,
               fontsize=6.5, frameon=False, handletextpad=0.3, columnspacing=1.2)
    fig.tight_layout(pad=0.3, rect=(0, 0, 1, 0.87))
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES / "rq4_effect_sizes.pdf", metadata={"CreationDate": None})
    fig.savefig(FIGURES / "rq4_effect_sizes.png", dpi=200)


if __name__ == "__main__":
    main()
