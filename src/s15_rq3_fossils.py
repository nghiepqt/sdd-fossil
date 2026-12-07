"""RQ3: what characterizes fossils? Fossils vs never-revised living specs without a placeholder (baseline).

Inputs: data/derived/living_features.parquet (s13); for the sample part, labels/sample_frame.csv,
labels/auto_features.csv (s09) and the double-coding sheets of both coders (labels/double/).
Definitions: s13 and README.md ("Key definitions").

Population (all living specs):
- Binary traits, fossil vs baseline, each with Wilson 95% CIs, chi-square and Cramer's V:
  repository still active (pushed >= 30 days after creation; only specs >= 30 days old), created by an AI
  agent, created in bulk (>= 10 living specs in the creation commit), created by an archive commit.
- Size and structure (snapshot): medians and IQR, Mann-Whitney U with the rank-biserial correlation as the
  effect size (positive = fossils larger).
- Fossils split by repository activity: in an active repository (a candidate "forgotten" spec, the project
  moved on) vs an inactive one (finished or abandoned project). Repeated for specs >= 90 days old.
Sample: body length (body lines, s09) of the coded fossils against the coded edited specs. Body completeness on the
sample is analysed with codebook v2.0 labels in s23 (section "labels_v2"). The codebook v1 labels of the 200
double-coded specs are kept here as "complete_v1" (both coders), as a consistency check only.
Human labels are only read here, never changed.

Writes section "rq3" of results/numbers.json and results/figures/rq3_fossil_traits.pdf/.png.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, mannwhitneyu
from statsmodels.stats.proportion import proportion_confint

from common import DERIVED, FIGURES, ROOT, update_numbers

LABELS = ROOT / "labels"
COLOR, BASE = "#2a78d6", "#a9a8a2"
INK, INK2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#ffffff"
GROUPS = {"fossil": "Fossil", "never_no_placeholder": "Never revised, no placeholder"}
OLD_DAYS = 90


def wilson(k, n):
    lo, hi = proportion_confint(k, n, alpha=0.05, method="wilson")
    return {"k": int(k), "n": int(n), "p": k / n, "ci_lo": lo, "ci_hi": hi}


def binary(df, mask_col, defined=None):
    """Share with the trait per group, chi-square and Cramer's V (2 x 2) between the two groups."""
    d = df if defined is None else df[defined]
    out, table = {}, []
    for g in GROUPS:
        x = d.loc[d["group"] == g, mask_col].astype(bool)
        out[g] = wilson(int(x.sum()), len(x))
        table.append([int(x.sum()), int((~x).sum())])
    chi2, p, _, _ = chi2_contingency(table, correction=False)
    out["chi2"], out["p_value"] = float(chi2), float(p)
    out["cramers_v"] = float(np.sqrt(chi2 / np.sum(table)))
    return out


def numeric(df, col):
    a = df.loc[df["group"] == "fossil", col].dropna()
    b = df.loc[df["group"] == "never_no_placeholder", col].dropna()
    u, p = mannwhitneyu(a, b, alternative="two-sided")
    q = lambda s: {"median": float(s.median()), "p25": float(s.quantile(.25)), "p75": float(s.quantile(.75))}
    return {"fossil": q(a), "never_no_placeholder": q(b), "p_value": float(p),
            "rank_biserial": float(2 * u / (len(a) * len(b)) - 1)}


def sample_part():
    frame = pd.read_csv(LABELS / "sample_frame.csv", dtype=str).set_index("item_id")
    auto = pd.read_csv(LABELS / "auto_features.csv").set_index("item_id")
    out = {"body_lines": {}, "complete_v1": {}}
    for g in ("fossil", "edited"):
        ids = frame.index[frame.group == g]
        s = auto.loc[auto.index.intersection(ids), "n_body_lines"]
        out["body_lines"][g] = {"n": int(len(s)), "median": float(s.median()),
                                "p25": float(s.quantile(.25)), "p75": float(s.quantile(.75))}
    for coder in ("tran", "nghiep"):
        sheet = pd.read_csv(LABELS / "double" / f"coding_sheet_{coder}.csv", dtype=str).set_index("item_id")
        sheet = sheet.join(frame[["group"]])
        out["complete_v1"][coder] = {g: wilson(int((v.body_completeness.str.lower() == "complete").sum()), len(v))
                                  for g, v in sheet.groupby("group")}
    return out


def figure(res):
    rows = [("Repository still active\n(pushed ≥ 30 d later)", res["repo_active"]),
            ("Created by an\nAI agent", res["created_by_agent"]),
            ("Created in bulk\n(≥ 10 specs per commit)", res["bulk_10plus"]),
            ("Created by an\narchive commit", res["created_in_archive_commit"])]
    plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.edgecolor": INK2,
                         "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2, "pdf.fonttype": 42})
    fig, ax = plt.subplots(figsize=(3.4, 2.15))
    h = 0.36
    for i, (label, r) in enumerate(rows):
        for j, (g, color) in enumerate((("fossil", COLOR), ("never_no_placeholder", BASE))):
            y = i + (j - 0.5) * (h + 0.04)
            p = 100 * r[g]["p"]
            ax.barh(y, p, height=h, color=color, linewidth=0, zorder=2)
            ax.errorbar(p, y, xerr=[[p - 100 * r[g]["ci_lo"]], [100 * r[g]["ci_hi"] - p]], fmt="none",
                        ecolor=INK, elinewidth=0.6, capsize=1.2, zorder=3)
            ax.text(100 * r[g]["ci_hi"] + 2.5, y, f"{p:.1f}", va="center", fontsize=6.5, color=INK)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows], fontsize=6.8)
    ax.tick_params(axis="y", length=0)
    ax.invert_yaxis()
    ax.set_xlim(0, 108)
    ax.set_xticks(range(0, 101, 20))
    ax.spines["bottom"].set_bounds(0, 100)
    ax.set_xlabel("Living specs in the group (%)")
    ax.xaxis.grid(True, color=GRID, linewidth=0.5, zorder=0)
    ax.spines[["top", "right"]].set_visible(False)
    handles = [plt.Rectangle((0, 0), 1, 1, color=COLOR), plt.Rectangle((0, 0), 1, 1, color=BASE)]
    ax.legend(handles, [GROUPS["fossil"], GROUPS["never_no_placeholder"]], loc="lower left",
              bbox_to_anchor=(0, 1.0), ncol=2, fontsize=6.5, frameon=False, handlelength=1, handleheight=0.8,
              borderaxespad=0.1, columnspacing=1.2)
    fig.tight_layout(pad=0.3)
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES / "rq3_fossil_traits.pdf", metadata={"CreationDate": None})
    fig.savefig(FIGURES / "rq3_fossil_traits.png", dpi=200)


def main():
    df = pd.read_parquet(DERIVED / "living_features.parquet")
    df = df[df["group"].isin(list(GROUPS))].copy()
    df["created_by_agent"] = df.creator == "agent"
    df["bulk_10plus"] = df.bulk_n >= 10
    active_defined = df.repo_active.notna()

    res = {
        "n": {g: int((df["group"] == g).sum()) for g in GROUPS},
        "repo_active": binary(df, "repo_active", active_defined),
        "created_by_agent": binary(df, "created_by_agent"),
        "bulk_10plus": binary(df, "bulk_10plus"),
        "created_in_archive_commit": binary(df, "created_in_archive_commit"),
        "numeric": {c: numeric(df, c) for c in ("n_lines", "n_shall", "n_scenario_blocks", "n_code_fences",
                                                "repo_n_living", "repo_n_spec_authors", "age_days")},
    }
    fos = df[df["group"] == "fossil"]
    res["fossil_by_activity"] = {
        "all_defined": wilson(int(fos.repo_active.sum()), int(fos.repo_active.notna().sum())),
        f"min_age_{OLD_DAYS}d": wilson(int(fos.loc[fos.age_days >= OLD_DAYS, "repo_active"].sum()),
                                       int((fos.age_days >= OLD_DAYS).sum())),
        "undefined_younger_than_30d": int(fos.repo_active.isna().sum()),
    }
    old = df[df.age_days >= OLD_DAYS]
    res[f"repo_active_min_age_{OLD_DAYS}d"] = binary(old, "repo_active", old.repo_active.notna())
    res["sample"] = sample_part()
    update_numbers("rq3", res)
    figure(res)

    pct = lambda r: f"{100 * r['p']:.1f}% [{100 * r['ci_lo']:.1f}, {100 * r['ci_hi']:.1f}] (n {r['n']:,})"
    print("groups:", res["n"])
    for k in ("repo_active", f"repo_active_min_age_{OLD_DAYS}d", "created_by_agent", "bulk_10plus",
              "created_in_archive_commit"):
        r = res[k]
        print(f"{k:<28} fossil {pct(r['fossil'])} | baseline {pct(r['never_no_placeholder'])} | V {r['cramers_v']:.3f}")
    for c, r in res["numeric"].items():
        print(f"{c:<20} fossil median {r['fossil']['median']:g} vs {r['never_no_placeholder']['median']:g}; "
              f"rank-biserial {r['rank_biserial']:+.3f}")
    print("fossils in an active repo:", {k: (pct(v) if isinstance(v, dict) else v)
                                         for k, v in res["fossil_by_activity"].items()})
    s = res["sample"]
    print("sample body lines:", s["body_lines"])
    print("sample complete (codebook v1, check only):",
          {c: {g: pct(v) for g, v in d.items()} for c, d in s["complete_v1"].items()})


if __name__ == "__main__":
    main()
