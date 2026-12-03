"""Draw the codebook v2 test set (labels/v2_test/) and count body lines by script.

100 specs (50 fossil, 50 edited) from the llm_only split, one per repository, without the trial items (V01-V20)
or any repository that appears in the trial. The Purpose section and HTML comments are replaced by markers (s11.prepare), so
the coders and the LLM read the same text and the placeholder does not reveal the group.

body_lines() is the denominator of both extents. Not counted: Purpose, HTML comments, headings, blank lines,
horizontal rules, code fences, table header and separator rows. A wrapped line belongs to the line before it.

Outputs: specs/Wxxx.md, specs_numbered/Wxxx.txt (body lines numbered), coding_sheet_TEMPLATE.csv (with n_body_lines), selection.csv (coders do not open it);
labels/v2_trial/body_lines.csv (the same count for the trial specs, for reference).
"""
import re

import numpy as np
import pandas as pd

from common import DERIVED, ROOT, connect
from s11_llm_label import prepare

SEED = 20261203
N_PER_GROUP = 50
N_CODED = 60   # decided 2026-12-03, before any labelling: code the first 60 of the random order (workload)
LABELS = ROOT / "labels"
OUT = LABELS / "v2_test"
FIELDS = ["is_spec", "requirements_extent", "implementation_extent", "body_completeness", "note"]

RE_FENCE = re.compile(r"^\s*(```|~~~)")
RE_HEADING = re.compile(r"^\s{0,3}#{1,6}(\s|$)")
RE_RULE = re.compile(r"^\s{0,3}([-*_])(\s*\1){2,}\s*$")
RE_LIST = re.compile(r"^\s*([-*+]|\d+[.)])\s+")
RE_SEP = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")
MARKERS = ("[Purpose section removed", "[HTML comment removed")


def body_flags(text):
    """For every line of a prepared spec text: does it start a body line?"""
    lines, flags, in_code, open_text = text.splitlines(), [], False, False
    for i, line in enumerate(lines):
        n = False
        if RE_FENCE.match(line):
            in_code, open_text = not in_code, False
        elif in_code:
            n = bool(line.strip())
        elif not line.strip() or RE_HEADING.match(line) or RE_RULE.match(line) or line.strip().startswith(MARKERS):
            open_text = False
        elif line.lstrip().startswith("|"):
            header = i + 1 < len(lines) and "|" in lines[i + 1] and RE_SEP.match(lines[i + 1])
            n = not (header or RE_SEP.match(line))
            open_text = False
        elif RE_LIST.match(line) or line.lstrip().startswith(">") or not open_text:
            n = True
            open_text = not line.endswith("  ")   # two trailing spaces: the author ends the line here
        else:
            open_text = not line.endswith("  ")   # continuation of the line before
        flags.append(n)
    return flags


def body_lines(text):
    """Number of body lines in a prepared spec text."""
    return sum(body_flags(text))


def numbered(text):
    """The spec text with a number in front of every body line."""
    out, k = [], 0
    for line, flag in zip(text.splitlines(), body_flags(text)):
        k += flag
        out.append(f"{k if flag else '':>4} | {line.rstrip()}".rstrip())
    return "\n".join(out)


def main():
    if list(OUT.glob("coding_sheet_[!T]*.csv")) or (OUT / "coding_sheet_T.csv").exists():
        raise SystemExit(f"{OUT} already holds coder sheets; not overwriting")
    frame = pd.read_csv(LABELS / "sample_frame.csv", dtype=str)
    trial = pd.read_csv(LABELS / "v2_trial" / "selection.csv", dtype=str)
    pool = frame[(frame.split == "llm_only") & ~frame.item_id.isin(trial.frame_item_id)
                 & ~frame.repo_name.isin(trial.repo_name)].sort_values("item_id")
    rng = np.random.default_rng(SEED)
    pool = pool.iloc[rng.permutation(len(pool))].drop_duplicates("repo_name")
    sel = pd.concat([pool[pool.group == g].head(N_PER_GROUP) for g in ("fossil", "edited")])
    assert len(sel) == 2 * N_PER_GROUP and sel.repo_name.is_unique
    sel = sel.iloc[rng.permutation(len(sel))].reset_index(drop=True)
    sel.insert(0, "test_id", [f"W{i:03d}" for i in range(1, len(sel) + 1)])
    content = dict(connect().sql(f"""SELECT file_url_sha16, content
        FROM read_parquet('{DERIVED / "living_content.parquet"}')
        WHERE file_url_sha16 IN (SELECT unnest(?::VARCHAR[]))""", params=[sorted(sel.file_url_sha16)]).fetchall())
    (OUT / "specs").mkdir(parents=True, exist_ok=True)
    texts = [prepare(content[s]) for s in sel.file_url_sha16]
    for i, t in zip(sel.test_id, texts):
        (OUT / "specs" / f"{i}.md").write_text(f"<!-- item {i} -->\n\n{t}\n", encoding="utf-8")
    (OUT / "specs_numbered").mkdir(exist_ok=True)
    for i, t in zip(sel.test_id, texts):
        (OUT / "specs_numbered" / f"{i}.txt").write_text(f"item {i}\n\n{numbered(t)}\n", encoding="utf-8")
    sel["n_body_lines"] = [body_lines(t) for t in texts]
    sheet = sel[["test_id", "n_body_lines"]].rename(columns={"test_id": "item_id"})
    sheet[FIELDS] = ""
    sheet.head(N_CODED).to_csv(OUT / "coding_sheet_TEMPLATE.csv", index=False)
    sel[["test_id", "item_id", "group", "file_url_sha16", "repo_name", "file_url", "n_bytes", "n_body_lines"]].rename(
        columns={"item_id": "frame_item_id"}).to_csv(OUT / "selection.csv", index=False)
    tr = pd.DataFrame([(p.stem, body_lines(prepare(p.read_text(encoding="utf-8"))))
                       for p in sorted((LABELS / "v2_trial" / "specs").glob("V*.md"))],
                      columns=["item_id", "n_body_lines"])
    tr.to_csv(LABELS / "v2_trial" / "body_lines.csv", index=False)
    print(sel.group.value_counts().to_dict(), "body lines:", sel.n_body_lines.describe()[["min", "50%", "max"]].to_dict())
    print(tr.set_index("item_id").n_body_lines.to_dict())


if __name__ == "__main__":
    main()
