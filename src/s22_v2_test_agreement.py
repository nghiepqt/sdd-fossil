"""Agreement of the two coders on the codebook v2.0 test set (labels/v2_test/, W001-W060).

Codebook v2.0 (labels/codebook_v2.md) was frozen on 2026-12-03, before either coder started. Both coders
labelled the 60 items independently. Per field: raw agreement, Cohen's kappa, Gwet's AC1, and for the two
ordinal extents linear-weighted kappa, adjacent and larger gaps, and a percentile bootstrap 95% CI of kappa
(items resampled, fixed seed). body_completeness is reported as agreement and AC1 when kappa is undefined.

Writes section "v2_test_double" of results/numbers.json and labels/v2_test/disagreements.csv (one row per item
with at least one differing field). Disagreements are listed, not resolved. This script never writes into a
coder sheet.
"""
import numpy as np
import pandas as pd

from common import ROOT, update_numbers
from s10_double_agreement import FIELDS, kappa, stats

V2 = ROOT / "labels" / "v2_test"
CODERS = ("N", "T")
SEED = 20261205
N_BOOT = 2000


def load():
    sheets = {}
    for c in CODERS:
        d = pd.read_csv(V2 / f"coding_sheet_{c}.csv", dtype=str, encoding="utf-8-sig").fillna("").set_index("item_id")
        for f, values in FIELDS.items():
            d[f] = d[f].str.strip().str.lower()
            bad = d[~d[f].isin(values)]
            if len(bad) and f == "is_spec":
                raise SystemExit(f"{c}: invalid or missing is_spec at {list(bad.index)}")
            bad = bad[d.loc[bad.index, "is_spec"] == "true"] if f != "is_spec" else bad
            if len(bad):
                raise SystemExit(f"{c}: invalid or missing {f} at {list(bad.index)}")
        sheets[c] = d
    a, b = sheets["N"], sheets["T"]
    if list(a.index) != list(b.index):
        raise SystemExit("the two sheets cover different items")
    if not (a.n_body_lines == b.n_body_lines).all():
        raise SystemExit("n_body_lines differs between the sheets: a coder edited it")
    return a, b


def boot_ci(x, y, cats, weighted=False):
    rng = np.random.default_rng(SEED)
    x, y, n = x.to_numpy(), y.to_numpy(), len(x)
    ks = []
    for _ in range(N_BOOT):
        i = rng.integers(0, n, n)
        k = kappa(x[i], y[i], cats, weighted)
        if k is not None:
            ks.append(k)
    return [float(np.percentile(ks, 2.5)), float(np.percentile(ks, 97.5))] if ks else None


def main():
    a, b = load()
    sel = pd.read_csv(V2 / "selection.csv", dtype=str).set_index("test_id")
    group = sel.loc[a.index, "group"]
    both = a.index[(a.is_spec == "true") & (b.is_spec == "true")]
    out = {"codebook": "v2.0 (labels/codebook_v2.md, frozen 2026-12-03)", "coders": list(CODERS),
           "items": int(len(a)), "items_is_spec_both": int(len(both)),
           "items_by_group": {k: int(v) for k, v in group.value_counts().items()},
           "bootstrap": {"seed": SEED, "n": N_BOOT}, "fields": {}}
    for f in FIELDS:
        ids = a.index if f == "is_spec" else both
        x, y = a.loc[ids, f], b.loc[ids, f]
        rec = {"all": stats(x, y, f)}
        if f != "is_spec":
            rec["all"]["kappa_ci95"] = boot_ci(x, y, FIELDS[f])
            if "kappa_linear" in rec["all"]:
                rec["all"]["kappa_linear_ci95"] = boot_ci(x, y, FIELDS[f], weighted=True)
            g = group.loc[ids]
            rec["by_group"] = {k: stats(x[g == k], y[g == k], f) for k in sorted(g.unique())}
        rec["marginals"] = {c: {k: int(v) for k, v in s.value_counts().items()} for c, s in (("N", x), ("T", y))}
        rec["confusion"] = {f"N={u}": {f"T={v}": int(((x == u) & (y == v)).sum()) for v in FIELDS[f]}
                            for u in FIELDS[f]}
        out["fields"][f] = rec
    dis = [i for i in a.index if any(a.at[i, f] != b.at[i, f] for f in FIELDS)]
    out["items_with_disagreement"] = len(dis)
    rows = []
    for i in dis:
        r = {"item_id": i, "n_body_lines": int(a.at[i, "n_body_lines"])}
        for f in FIELDS:
            r[f"{f}_N"], r[f"{f}_T"] = a.at[i, f], b.at[i, f]
        r["note_N"], r["note_T"] = a.at[i, "note"], b.at[i, "note"]
        rows.append(r)
    pd.DataFrame(rows).to_csv(V2 / "disagreements.csv", index=False)
    update_numbers("v2_test_double", out)

    fmt = lambda v: " n/a" if v is None else f"{v:4.2f}"
    for f, rec in out["fields"].items():
        s = rec["all"]
        ci = s.get("kappa_ci95")
        print(f"{f:<22} n={s['n']} agree {s['agreement']:.0%}  kappa {fmt(s['kappa'])}"
              + (f" [{ci[0]:.2f}, {ci[1]:.2f}]" if ci else "")
              + (f"  k_lin {fmt(s['kappa_linear'])}  off1 {s['off_by_one']} off2+ {s['off_by_two_or_more']}"
                 if "kappa_linear" in s else "") + f"  AC1 {fmt(s['ac1'])}")
        print("   marginals", rec["marginals"])
    print(f"{len(dis)} items with a disagreement -> {(V2 / 'disagreements.csv').relative_to(ROOT)}")


if __name__ == "__main__":
    main()
