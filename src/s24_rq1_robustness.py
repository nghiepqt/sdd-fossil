"""RQ1 robustness to repository dominance (proposal v2, RQ1 "Robustness"; AGENTS.md Sec. 7.1).

A few repositories hold many living specs, and fossils cluster by repository (s01). The RQ1 shares weight every
spec equally, so large repositories weigh more. The cluster bootstrap (s07) widens the CIs but keeps the point
estimates. This script asks whether the point estimates themselves depend on large repositories:

1. Per-repository cap: at most CAP specs per repository (CAPS; CAP = 3 as in the coding sample and s16), drawn at
   random, N_DRAWS draws with a fixed seed: median and range of each share.
2. Repository-level aggregation: the share within each repository, then the mean over repositories (each
   repository weighs 1), over all repositories and over those with >= K_MAIN living specs (s01); percentile
   bootstrap CI over repositories (B, fixed seed).
3. Leave-largest-out: the shares without the TOP repositories with the most living specs (ties broken by name),
   for TOP in TOPS, and without the top 1% of repositories.

Shares (all over living specs; definitions of s00 and s06): never revised, placeholder at the snapshot, fossil,
placeholder revised (placeholder and >= 1 revision), no placeholder, edited (>= 1 other edit), merge only.
The summary gives, per share, the largest absolute gap (percentage points) between the main estimate and any
variant, and separately over the leave-largest-out variants (do a few large repositories drive the result?) and
over the caps and repository means (does it change when every repository weighs the same?).

Needs data/derived/living_revisions.parquet (s06). Writes section "rq1_robustness" of results/numbers.json and
results/tables/rq1_robustness.csv.
"""
import numpy as np
import pandas as pd

from common import DERIVED, RESULTS, connect, update_numbers
from s01_repo_fossil_dist import K_MAIN

SEED = 20261207
CAPS, N_DRAWS = (1, 3, 10), 100
TOPS, TOP_SHARE = (1, 10), 0.01
B = 1000
METRICS = ["never_revised", "placeholder", "fossil", "placeholder_revised", "no_placeholder", "edited",
           "merge_only"]


def specs():
    con = connect()
    rev = DERIVED / "living_revisions.parquet"
    return con.sql(f"""
        WITH r AS (SELECT file_url_sha16, count(*) FILTER (WHERE NOT is_merge) AS other_edits
                   FROM read_parquet('{rev}') GROUP BY 1)
        SELECT l.repo_name,
               l.revisions = 0 AS never_revised,
               l.placeholder = 1 AS placeholder,
               l.fossil_class = 'fossil' AS fossil,
               l.fossil_class = 'placeholder_revised' AS placeholder_revised,
               l.placeholder = 0 AS no_placeholder,
               coalesce(r.other_edits, 0) > 0 AS edited,
               l.revisions > 0 AND coalesce(r.other_edits, 0) = 0 AS merge_only
        FROM living l LEFT JOIN r USING (file_url_sha16)
        ORDER BY l.file_url_sha16""").df()


def shares(d):
    return {m: float(d[m].mean()) for m in METRICS}


def main():
    df = specs()
    rng = np.random.default_rng(SEED)
    sizes = df.repo_name.value_counts()
    ranked = sorted(sizes.index, key=lambda r: (-sizes[r], r))
    main_sh = shares(df)
    out = {"definitions": {"caps": list(CAPS), "draws": N_DRAWS, "tops": list(TOPS), "top_share": TOP_SHARE,
                           "k_min_specs": K_MAIN, "bootstrap_b": B, "seed": SEED},
           "n": {"living": int(len(df)), "repos": int(len(sizes)),
                 "largest_repo_specs": int(sizes[ranked[0]]),
                 "largest_repo_share": float(sizes[ranked[0]] / len(df))},
           "main": main_sh, "variants": {}}
    rows = [{"variant": "main (all specs)", "specs": len(df), "repos": len(sizes), **main_sh}]

    # 1. per-repository cap
    repo = df.repo_name.to_numpy()
    for cap in CAPS:
        draws = []
        for _ in range(N_DRAWS):
            d = df.assign(_k=rng.random(len(df))).sort_values(["repo_name", "_k"])
            draws.append(shares(d[d.groupby("repo_name").cumcount() < cap]))
        n_kept = int(np.minimum(sizes, cap).sum())
        rec = {m: {"median": float(np.median([x[m] for x in draws])), "min": float(min(x[m] for x in draws)),
                   "max": float(max(x[m] for x in draws))} for m in METRICS}
        out["variants"][f"cap_{cap}"] = {"specs": n_kept, "repos": int(len(sizes)), "shares": rec}
        rows.append({"variant": f"at most {cap} per repo (median of {N_DRAWS} draws)", "specs": n_kept,
                     "repos": len(sizes), **{m: rec[m]["median"] for m in METRICS}})

    # 2. repository-level aggregation: mean of per-repository shares
    per_repo = df.groupby("repo_name")[METRICS].mean()
    for label, pr in (("repo_mean_all", per_repo), (f"repo_mean_min_{K_MAIN}", per_repo[sizes[per_repo.index] >= K_MAIN])):
        x = pr.to_numpy(float)
        w = rng.multinomial(len(x), np.full(len(x), 1 / len(x)), size=B) / len(x)   # B x R weights, rows sum to 1
        boot = w @ x
        rec = {m: {"mean": float(x[:, j].mean()), "ci_lo": float(np.percentile(boot[:, j], 2.5)),
                   "ci_hi": float(np.percentile(boot[:, j], 97.5))} for j, m in enumerate(METRICS)}
        specs_in = int(sizes[pr.index].sum())
        out["variants"][label] = {"specs": specs_in, "repos": int(len(pr)), "shares": rec}
        rows.append({"variant": "mean of per-repo shares" + ("" if label == "repo_mean_all" else
                                                               f" (repos >= {K_MAIN} specs)"),
                     "specs": specs_in, "repos": len(pr), **{m: rec[m]["mean"] for m in METRICS}})

    # 3. leave-largest-out
    n_top_share = max(1, int(round(TOP_SHARE * len(sizes))))
    for top, label in [(t, f"drop_top_{t}") for t in TOPS] + [(n_top_share, "drop_top_1pct")]:
        d = df[~df.repo_name.isin(ranked[:top])]
        sh = shares(d)
        out["variants"][label] = {"specs": int(len(d)), "repos": int(len(sizes) - top), "repos_dropped": top,
                                  "specs_dropped_share": float(1 - len(d) / len(df)), "shares": sh}
        rows.append({"variant": f"without the {top} largest repos" + (" (top 1%)" if label.endswith("pct") else ""),
                     "specs": len(d), "repos": len(sizes) - top, **sh})

    table = pd.DataFrame(rows)
    gap = (table[METRICS].sub(pd.Series(main_sh)).abs().max() * 100)
    out["max_abs_gap_pp"] = {m: float(gap[m]) for m in METRICS}
    # two different questions: do a few large repositories drive the result (leave-largest-out), and does it
    # change when every repository weighs the same (caps and repository means)
    drop = table.variant.str.startswith("without")
    out["max_abs_gap_pp_drop_top"] = {m: float((table.loc[drop, m] - main_sh[m]).abs().max() * 100) for m in METRICS}
    out["max_abs_gap_pp_repo_weighting"] = {m: float((table.loc[~drop & (table.index > 0), m] - main_sh[m])
                                                     .abs().max() * 100) for m in METRICS}
    update_numbers("rq1_robustness", out)
    (RESULTS / "tables").mkdir(parents=True, exist_ok=True)
    table.to_csv(RESULTS / "tables" / "rq1_robustness.csv", index=False, float_format="%.4f")

    print(f"living specs {len(df):,} in {len(sizes):,} repos; largest repo {sizes[ranked[0]]:,} specs "
          f"({100 * out['n']['largest_repo_share']:.2f}%); top 1% = {n_top_share} repos")
    pd.set_option("display.width", 200)
    show = table.copy()
    show[METRICS] = (show[METRICS] * 100).round(1)
    print(show.to_string(index=False))
    print("max |gap| to main (pp):", {m: round(v, 1) for m, v in out["max_abs_gap_pp"].items()})
    print("  leave-largest-out only:", {m: round(v, 1) for m, v in out["max_abs_gap_pp_drop_top"].items()})
    print("  repository weighting only:", {m: round(v, 1) for m, v in out["max_abs_gap_pp_repo_weighting"].items()})


if __name__ == "__main__":
    main()
