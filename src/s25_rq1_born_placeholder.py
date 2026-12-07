"""RQ1 among living specs born with the placeholder (proposal v2, RQ1 "(to be decided)"; done on 2026-12-07).

Question: of the living specs whose first version held the archive placeholder, how many are fossils (never
revised), how many kept it through a revision, and how many were fixed (placeholder gone at the snapshot)?

Why it needs an estimate: SpecMine holds only the snapshot content, so "born with the placeholder" is known only
where git history was read (s17, the coded sample). The archive-commit flag of s13 is not a usable proxy: on the
sample, only part of the edited specs created by an archive commit were born with the placeholder (printed below).

Decomposition of the living specs born with the placeholder (population counts from s06, numbers.json
"revision_split.type_by_placeholder"):
    born = F + R_ph + r_e * E0 + x * M0
- F: fossils (never revised, placeholder at the snapshot; never revised, so the snapshot is the first version);
- R_ph: revised specs with the placeholder at the snapshot (edited or merge-only). Taken as born with it: on the
  sample, every spec with the placeholder at the snapshot also had it in its first version (checked below);
- E0: edited specs without the placeholder at the snapshot; r_e = share of them born with it, i.e. fixed, from
  the coded edited sample (s17; Wilson CI and a cluster-bootstrap CI over repositories);
- M0: merge-only specs (revised only by archive merges) without the placeholder at the snapshot; x = share of them
  born with it (fixed by an archive merge). No sample covers them, so x is unknown. x = 0 gives the upper bound
  of the fossil share; x = 1 the hard lower bound. On the sample, few fills happen in an archive commit
  (s17 "filled_in_archive_commit"), which suggests x is small, but this is not a measurement of x.
Shares among the born specs: fossil, placeholder kept through a revision, fixed.

Inputs: results/numbers.json (s06, s17), data/derived/sample_history.csv (s17), labels/sample_frame.csv (s08),
data/derived/living_features.parquet (s13, only for the proxy check). Writes section "rq1_born_placeholder".
"""
import json

import numpy as np
import pandas as pd
from statsmodels.stats.proportion import proportion_confint

from common import DERIVED, NUMBERS, ROOT, update_numbers

SEED, B = 20261207, 2000


def wilson(k, n):
    lo, hi = proportion_confint(k, n, alpha=0.05, method="wilson")
    return {"k": int(k), "n": int(n), "p": k / n, "ci_lo": float(lo), "ci_hi": float(hi)}


def flag(s):
    return s.astype(str).str.lower().eq("true")


def decompose(c, r_e, x):
    fixed_e, fixed_m = r_e * c["E0"], x * c["M0"]
    born = c["F"] + c["R_ph"] + fixed_e + fixed_m
    return {"born": born, "fixed_edited": fixed_e, "fixed_merge_only": fixed_m,
            "fossil": c["F"] / born, "kept_through_revision": c["R_ph"] / born,
            "fixed": (fixed_e + fixed_m) / born, "born_share_of_living": born / c["living"]}


def main():
    n = json.loads(NUMBERS.read_text())
    t = n["revision_split"]["type_by_placeholder"]
    c = {"living": n["revision_split"]["type_by_placeholder"]["n"], "F": t["none"]["placeholder"]["k"],
         "R_ph_edited": t["edited"]["placeholder"]["k"], "R_ph_merge_only": t["merge_only"]["placeholder"]["k"],
         "E0": t["edited"]["no_placeholder"]["k"], "M0": t["merge_only"]["no_placeholder"]["k"]}
    c["R_ph"] = c["R_ph_edited"] + c["R_ph_merge_only"]

    h = pd.read_csv(DERIVED / "sample_history.csv", dtype=str)
    h = h[h.status == "ok"].copy()
    h["first"], h["snap"] = flag(h.first_has_placeholder), flag(h.snapshot_has_placeholder)
    # checks: a spec with the placeholder at the snapshot was born with it (fossils and edited specs)
    snap_ph = h[h.snap]
    checks = {"first_given_snapshot_placeholder": {g: wilson(int(d["first"].sum()), len(d))
                                                   for g, d in snap_ph.groupby("group")}}
    # the archive-commit flag as a proxy for "born with the placeholder" (edited specs)
    frame = pd.read_csv(ROOT / "labels" / "sample_frame.csv", dtype=str).set_index("item_id")
    lf = pd.read_parquet(DERIVED / "living_features.parquet", columns=["file_url_sha16", "created_in_archive_commit"])
    ed = h[h.group == "edited"].join(frame.file_url_sha16, on="item_id").merge(lf, on="file_url_sha16")
    checks["edited_born_given_archive_commit"] = {
        str(bool(k)).lower(): wilson(int(d["first"].sum()), len(d)) for k, d in ed.groupby("created_in_archive_commit")}

    # r_e: edited specs without the placeholder at the snapshot that were born with it (fixed)
    e0 = h[(h.group == "edited") & ~h.snap]
    r = wilson(int(e0["first"].sum()), len(e0))
    per_repo = e0.groupby("repo_name")["first"].agg(["sum", "count"]).to_numpy(float)
    rng = np.random.default_rng(SEED)
    w = rng.multinomial(len(per_repo), np.full(len(per_repo), 1 / len(per_repo)), size=B)
    boot = (w @ per_repo[:, 0]) / (w @ per_repo[:, 1])
    r["boot_lo"], r["boot_hi"] = (float(np.percentile(boot, q)) for q in (2.5, 97.5))
    r["repos"] = int(len(per_repo))

    scen = {"x0": decompose(c, r["p"], 0.0), "x1": decompose(c, r["p"], 1.0),
            "x0_r_lo": decompose(c, r["boot_lo"], 0.0), "x0_r_hi": decompose(c, r["boot_hi"], 0.0)}
    # fossil share among born specs, x = 0, with the bootstrap of r_e propagated
    boot_fossil = c["F"] / (c["F"] + c["R_ph"] + boot * c["E0"])
    fossil_x0 = {"p": scen["x0"]["fossil"], "ci_lo": float(np.percentile(boot_fossil, 2.5)),
                 "ci_hi": float(np.percentile(boot_fossil, 97.5))}
    out = {"counts": c, "r_edited_fixed": r, "scenarios": scen, "fossil_share_x0": fossil_x0, "checks": checks,
           "filled_in_archive_commit": n["sample_history"]["filled_in_archive_commit"],
           "definitions": {"bootstrap_b": B, "seed": SEED,
                           "born": "F + R_ph + r_e * E0 + x * M0 (see s25 docstring)"}}
    update_numbers("rq1_born_placeholder", out)

    pc = lambda p: f"{100 * p:.1f}%"
    print("population:", c)
    print("check, first version has the placeholder when the snapshot has it:",
          {g: f"{v['k']}/{v['n']}" for g, v in checks["first_given_snapshot_placeholder"].items()})
    print("proxy check, edited born with it by archive-commit creation:",
          {k: f"{v['k']}/{v['n']} = {pc(v['p'])}" for k, v in checks["edited_born_given_archive_commit"].items()})
    print(f"r_e (edited, no placeholder at snapshot, born with it): {r['k']}/{r['n']} = {pc(r['p'])} "
          f"Wilson [{pc(r['ci_lo'])}, {pc(r['ci_hi'])}] bootstrap [{pc(r['boot_lo'])}, {pc(r['boot_hi'])}]")
    for k, s in scen.items():
        print(f"{k:<8} born {s['born']:>9,.0f} ({pc(s['born_share_of_living'])} of living): fossil {pc(s['fossil'])}, "
              f"kept through a revision {pc(s['kept_through_revision'])}, fixed {pc(s['fixed'])}")
    print(f"fossil share among born specs (x = 0): {pc(fossil_x0['p'])} [{pc(fossil_x0['ci_lo'])}, {pc(fossil_x0['ci_hi'])}]")


if __name__ == "__main__":
    main()
