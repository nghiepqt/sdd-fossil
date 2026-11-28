"""Agreement of the two coders on the double-coding set (codebook v1, frozen 2026-11-20).

Reads the two coder sheets in labels/double/ (every coding_sheet_*.csv except the template), checks that
both cover the same items and are complete, and reports per field:
- raw agreement, Cohen's kappa, and for the ordinal extents linear-weighted kappa;
- Gwet's AC1, because requirements extent and body completeness are highly skewed (most specs are
  `dominant` / `complete`), and kappa is then low even under high agreement (the kappa paradox);
- the same on batch 1 only (D001-D100, the 50+50 fallback), and per group (fossil / edited, from the key);
- the confusion matrix.

Writes section "double" of results/numbers.json. Disagreements are counted but not resolved: the study
reports inter-coder agreement only (team decision, 2026-11-28).

Coder N labelled the set twice. The first round (labels/double/round1/coding_sheet_nghiep.csv, as committed
in 2ea3d0e) had low agreement with T; N then re-coded all 200 items from scratch with the same codebook.
"double" uses the second round. Agreement of the first round with T is kept, overall only, in section
"double_round1", for the record.
Human labels are filled in by the students only; this script never writes into a coder sheet.
"""
import json

import numpy as np
import pandas as pd

from common import ROOT, update_numbers

DOUBLE = ROOT / "labels" / "double"
FIELDS = {
    "is_spec": ["true", "false"],
    "requirements_extent": ["none", "incidental", "substantial", "dominant"],
    "implementation_extent": ["none", "incidental", "substantial", "dominant"],
    "body_completeness": ["complete", "skeletal", "near_empty"],
}
ORDINAL = {"requirements_extent", "implementation_extent"}


def load_sheets():
    paths = sorted(p for p in DOUBLE.glob("coding_sheet_*.csv") if "TEMPLATE" not in p.name)
    if len(paths) != 2:
        raise SystemExit(f"expected 2 coder sheets in {DOUBLE}, found {[p.name for p in paths]}")
    sheets = {}
    for p in paths:
        d = pd.read_csv(p, dtype=str, encoding="utf-8-sig").fillna("").set_index("item_id")
        for f, values in FIELDS.items():
            d[f] = d[f].str.strip().str.lower()
            bad = d[~d[f].isin(values + [""])]
            if len(bad):
                raise SystemExit(f"{p.name}: invalid {f} values {sorted(set(bad[f]))}")
        sheets[p.stem.replace("coding_sheet_", "")] = d
    (na, a), (nb, b) = sheets.items()
    if sorted(a.index) != sorted(b.index):
        raise SystemExit("the two sheets cover different items")
    coded = [i for i in a.index if all(a.at[i, f] and b.at[i, f] for f in FIELDS if f != "is_spec" or True)]
    return na, a, nb, b.loc[a.index], coded


def kappa(x, y, cats, weighted=False):
    idx = {c: i for i, c in enumerate(cats)}
    m = np.zeros((len(cats), len(cats)))
    for u, v in zip(x, y):
        m[idx[u], idx[v]] += 1
    m /= m.sum()
    i, j = np.indices(m.shape)
    w = np.abs(i - j) / (len(cats) - 1) if weighted else (i != j).astype(float)
    exp = np.outer(m.sum(1), m.sum(0))
    denom = (w * exp).sum()
    return None if denom == 0 else float(1 - (w * m).sum() / denom)


def gwet_ac1(x, y, cats):
    """Gwet's AC1 for two raters (unweighted): (pa - pe) / (1 - pe), pe = sum_k pi_k (1 - pi_k) / (K - 1)."""
    pa = float(np.mean(np.asarray(x) == np.asarray(y)))
    pi = np.array([(np.sum(np.asarray(x) == c) + np.sum(np.asarray(y) == c)) / (2 * len(x)) for c in cats])
    pe = float((pi * (1 - pi)).sum() / (len(cats) - 1))
    return None if pe == 1 else (pa - pe) / (1 - pe)


def stats(x, y, f):
    cats = FIELDS[f]
    out = {"n": int(len(x)), "agreement": float(np.mean(x.values == y.values)),
           "kappa": kappa(x, y, cats), "ac1": gwet_ac1(x, y, cats)}
    if f in ORDINAL:
        out["kappa_linear"] = kappa(x, y, cats, weighted=True)
        r = {c: k for k, c in enumerate(cats)}
        diff = (y.map(r) - x.map(r)).abs()
        out["off_by_one"] = int((diff == 1).sum())
        out["off_by_two_or_more"] = int((diff >= 2).sum())
    return out


def main():
    na, a, nb, b, coded = load_sheets()
    key = pd.read_csv(ROOT / "labels" / "sample_frame.csv", dtype=str).set_index("item_id")
    a, b = a.loc[coded], b.loc[coded]
    group = key.loc[coded, "group"]
    batch = a["batch"]

    result = {"codebook": "v1 (frozen 2026-11-20)", "coders": [na, nb], "items_coded": len(coded),
              "items_by_group": {k: int(v) for k, v in group.value_counts().items()}, "fields": {}}
    for f in FIELDS:
        x, y = a[f], b[f]
        rec = {"all": stats(x, y, f), "batch1": stats(x[batch == "1"], y[batch == "1"], f),
               "by_group": {g: stats(x[group == g], y[group == g], f) for g in sorted(group.unique())},
               "marginals": {na: {k: int(v) for k, v in x.value_counts().items()},
                             nb: {k: int(v) for k, v in y.value_counts().items()}},
               "confusion": {f"{na}={u}": {f"{nb}={v}": int(((x == u) & (y == v)).sum()) for v in FIELDS[f]}
                             for u in FIELDS[f]}}
        result["fields"][f] = rec

    dis = [i for i in coded if any(a.at[i, f] != b.at[i, f] for f in FIELDS)]
    result["items_with_disagreement"] = len(dis)

    update_numbers("double", result)

    r1 = pd.read_csv(DOUBLE / "round1" / f"coding_sheet_{na}.csv", dtype=str, encoding="utf-8-sig").fillna("")
    r1 = r1.set_index("item_id").loc[coded]
    for f in FIELDS:
        r1[f] = r1[f].str.strip().str.lower()
    update_numbers("double_round1", {
        "coder_recoded": na, "source": "labels/double/round1 (commit 2ea3d0e)", "items": len(coded),
        "fields": {f: stats(r1[f], b[f], f) for f in FIELDS},
        "labels_changed": {f: int((r1[f] != a[f]).sum()) for f in FIELDS}})
    print(f"coders {na} vs {nb}, {len(coded)} items ({result['items_by_group']}); "
          f"{len(dis)} items with at least one disagreement")
    print(f"{'field':<23}{'scope':<9}{'agree':>7}{'kappa':>8}{'k_lin':>8}{'AC1':>7}")
    fmt = lambda v: "   n/a" if v is None else f"{v:6.2f}"
    for f, rec in result["fields"].items():
        for scope in ("all", "batch1"):
            s = rec[scope]
            print(f"{f:<23}{scope:<9}{s['agreement']:7.0%}{fmt(s['kappa']):>8}{fmt(s.get('kappa_linear')):>8}"
                  f"{fmt(s['ac1']):>7}")


if __name__ == "__main__":
    main()
