"""Prepare the Rule 4a calibration session (codebook v1 -> v2). Writes no labels.

Double coding showed a systematic gap on implementation_extent: coder N rated lower than coder T on 97 of 200
specs (T higher on 35), mostly T substantial/dominant vs N none/incidental. This script picks the specs where
the two coders are furthest apart, for the two coders to go through line by line and turn their decisions into
written rules (codebook v2).

Selection (fixed seed): specs with at most MAX_LINES body lines (so a session of about 45 minutes can cover
them), N_MAIN with T >= N + 2 on implementation_extent (the main pattern) and N_REVERSE with N >= T + 2.

Writes labels/calibration/:
- items/<item_id>.md: the spec with its body lines numbered (Rule 3 body lines: no headings, blank lines,
  Purpose section or HTML comments), both coders' labels and notes, and a "signals" mark on lines that name a
  code element (backticks, file path, CamelCase or snake_case name, call like f(), code block). A signal is a
  prompt for discussion, not a label: Rule 4a decides.
- line_sheet.csv: one row per body line, with empty columns label_T, label_N, label_agreed
  (requirement / implementation / neither) and rule_note, filled by the coders only.
- selection.csv: the items, their labels and why they were picked.
"""
import re

import numpy as np
import pandas as pd

from common import ROOT

SEED = 20261126
MAX_LINES, N_MAIN, N_REVERSE = 60, 8, 2
LABELS = ROOT / "labels"
OUT = LABELS / "calibration"
ORDER = {"none": 0, "incidental": 1, "substantial": 2, "dominant": 3}
RE_PURPOSE = re.compile(r"^##\s+Purpose\s*$.*?(?=^##\s|\Z)", re.M | re.S | re.I)
RE_HTML = re.compile(r"<!--.*?-->", re.S)
SIGNALS = [
    ("backticks", re.compile(r"`[^`]+`")),
    ("file path", re.compile(r"[\w.-]+/[\w./-]*\.\w{1,5}\b|\b[\w-]+\.(?:ts|tsx|js|jsx|py|go|rs|java|kt|swift|rb|"
                             r"php|cs|cpp|h|json|ya?ml|toml|sql|sh|vue|dart)\b")),
    ("CamelCase name", re.compile(r"\b[A-Z][a-z0-9]+(?:[A-Z][a-z0-9]+)+\b|\b[a-z]+(?:[A-Z][a-z0-9]+)+\b")),
    ("snake_case name", re.compile(r"\b[a-z0-9]+(?:_[a-z0-9]+)+\b")),
    ("call", re.compile(r"\b\w+\(\)")),
]


def numbered(text):
    """(kind, number or None, line) for every line after the item header; body lines get numbers 1..n."""
    if text.startswith("<!-- item "):
        text = text.split("\n", 1)[1]
    purpose = RE_PURPOSE.search(text)
    p_span = purpose.span() if purpose else (-1, -1)
    html = [m.span() for m in RE_HTML.finditer(text)]
    out, pos, n, in_code = [], 0, 0, False
    for ln in text.splitlines():
        start = pos
        pos += len(ln) + 1
        if p_span[0] <= start < p_span[1]:
            out.append(("purpose", None, ln))
            continue
        if any(a <= start < b for a, b in html):
            out.append(("html", None, ln))
            continue
        if ln.lstrip().startswith("```"):
            in_code = not in_code
        if not ln.strip() or ln.lstrip().startswith("#"):
            out.append(("other", None, ln))
            continue
        n += 1
        out.append(("body", n, ln))
    return out


def signals(line, in_code):
    hits = [name for name, rx in SIGNALS if rx.search(line)]
    return (["code block"] if in_code else []) + hits


def main():
    frame = pd.read_csv(LABELS / "sample_frame.csv", dtype=str).set_index("item_id")
    auto = pd.read_csv(LABELS / "auto_features.csv").set_index("item_id")
    t = pd.read_csv(LABELS / "double" / "coding_sheet_tran.csv", dtype=str).set_index("item_id")
    n = pd.read_csv(LABELS / "double" / "coding_sheet_nghiep.csv", dtype=str).set_index("item_id")
    ids = sorted(set(t.index) & set(n.index))
    d = pd.DataFrame({"group": frame.loc[ids, "group"], "T": t.loc[ids, "implementation_extent"].str.lower(),
                      "N": n.loc[ids, "implementation_extent"].str.lower(),
                      "body_lines": auto.loc[ids, "n_body_lines"]}, index=ids)
    d["gap"] = d["T"].map(ORDER) - d["N"].map(ORDER)
    short = d[d.body_lines <= MAX_LINES]
    rng = np.random.default_rng(SEED)
    pick = lambda pool, k: list(pool.index[np.sort(rng.choice(len(pool), min(k, len(pool)), replace=False))])
    main_ids = pick(short[short.gap >= 2], N_MAIN)
    rev_ids = pick(short[short.gap <= -2], N_REVERSE)

    (OUT / "items").mkdir(parents=True, exist_ok=True)
    sel, rows = [], []
    for kind, chosen in (("T higher by >= 2", main_ids), ("N higher by >= 2", rev_ids)):
        for i in chosen:
            text = (LABELS / "double" / "specs" / f"{i}.md").read_text(encoding="utf-8")
            url = text.split("|", 1)[1].split("-->", 1)[0].strip() if text.startswith("<!-- item ") else ""
            md = [f"# {i} ({d.at[i, 'group']})", "", f"Source: {url}", "",
                  "| | implementation | requirements | completeness |", "|---|---|---|---|",
                  f"| T | {t.at[i, 'implementation_extent']} | {t.at[i, 'requirements_extent']} | "
                  f"{t.at[i, 'body_completeness']} |",
                  f"| N | {n.at[i, 'implementation_extent']} | {n.at[i, 'requirements_extent']} | "
                  f"{n.at[i, 'body_completeness']} |", "",
                  f"Note T: {t.at[i, 'note'] if isinstance(t.at[i, 'note'], str) else '(none)'}",
                  f"Note N: {n.at[i, 'note'] if isinstance(n.at[i, 'note'], str) else '(none)'}", "",
                  "Body lines are numbered (Rule 3). `!` marks a line that names a code element; Rule 4a decides "
                  "whether it is implementation.", "", "```text"]
            in_code = False
            for k, num, ln in numbered(text):
                if ln.lstrip().startswith("```"):
                    in_code = not in_code
                sig = signals(ln, in_code and not ln.lstrip().startswith("```")) if k == "body" else []
                if k == "body":
                    md.append(f"{num:>3} {'!' if sig else ' '} {ln}")
                    rows.append({"item_id": i, "line_no": num, "text": ln.strip()[:300],
                                 "signals": "; ".join(sig), "label_T": "", "label_N": "", "label_agreed": "",
                                 "rule_note": ""})
                elif k == "other":
                    md.append(f"        {ln}")
                elif k == "purpose":
                    md.append("        [Purpose: skipped, Rule 1]" if ln.lower().startswith("## purpose") else "")
                else:
                    md.append("        [HTML comment: not a body line, Rule 4b]")
            md.append("```")
            (OUT / "items" / f"{i}.md").write_text("\n".join(x for x in md if x is not None) + "\n", encoding="utf-8")
            sel.append({"item_id": i, "why": kind, "group": d.at[i, "group"], "impl_T": d.at[i, "T"],
                        "impl_N": d.at[i, "N"], "body_lines": int(d.at[i, "body_lines"])})
    pd.DataFrame(sel).to_csv(OUT / "selection.csv", index=False)
    pd.DataFrame(rows).to_csv(OUT / "line_sheet.csv", index=False)
    print(f"pool: {int((short.gap >= 2).sum())} main, {int((short.gap <= -2).sum())} reverse (<= {MAX_LINES} lines)")
    print(pd.DataFrame(sel).to_string(index=False))
    print(f"{len(rows)} body lines, {sum(1 for r in rows if r['signals'])} with a signal")


if __name__ == "__main__":
    main()
