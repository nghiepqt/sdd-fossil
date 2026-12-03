"""Trial set for the codebook v2 draft (commit a915404; now labels/codebook_v2.md).

Draws 20 specs (10 fossil, 10 edited) from the llm_only split of the coding sample. No human has coded these
items. The two coders label them independently with the v2 draft; their agreement is then compared with the
agreement reached with codebook v1 on the double-coding set.

The trial items must be left out of any later v2 test set (labels/v2_trial/selection.csv lists them).

Outputs (labels/v2_trial/):
  specs/Vxx.md                 spec text, header without the URL (v2 Rule 1: decide from the spec text only)
  coding_sheet_TEMPLATE.csv    empty sheet; each coder works on a copy (coding_sheet_N.csv, coding_sheet_T.csv)
  selection.csv                mapping to the sample frame, group and URL; coders do not open it
"""
import numpy as np
import pandas as pd

from common import DERIVED, ROOT, connect

SEED = 20261129
N_PER_GROUP = 10
OUT = ROOT / "labels" / "v2_trial"
FIELDS = ["is_spec", "requirements_extent", "implementation_extent", "body_completeness", "note"]


def main():
    frame = pd.read_csv(ROOT / "labels" / "sample_frame.csv", dtype=str)
    pool = frame[frame.split == "llm_only"].sort_values("item_id")
    rng = np.random.default_rng(SEED)
    picks = []
    for group in ("fossil", "edited"):
        sub = pool[pool.group == group]
        picks.append(sub.iloc[np.sort(rng.choice(len(sub), N_PER_GROUP, replace=False))])
    sel = pd.concat(picks)
    assert sel.repo_name.is_unique
    # mix both groups in one random order so that the order does not reveal the group
    sel = sel.iloc[rng.permutation(len(sel))].reset_index(drop=True)
    sel.insert(0, "trial_id", [f"V{i:02d}" for i in range(1, len(sel) + 1)])

    con = connect()
    content = dict(con.sql(f"""SELECT file_url_sha16, content FROM read_parquet('{DERIVED / "living_content.parquet"}')
        WHERE file_url_sha16 IN (SELECT unnest(?::VARCHAR[]))""", params=[sorted(sel.file_url_sha16)]).fetchall())
    assert len(content) == len(sel)

    if OUT.exists() and any(OUT.glob("coding_sheet_[!T]*.csv")):
        raise SystemExit(f"{OUT} already holds coder sheets; not overwriting")
    (OUT / "specs").mkdir(parents=True, exist_ok=True)
    for row in sel.itertuples():
        (OUT / "specs" / f"{row.trial_id}.md").write_text(
            f"<!-- item {row.trial_id} -->\n\n{content[row.file_url_sha16]}", encoding="utf-8")
    sheet = pd.DataFrame({"item_id": sel.trial_id})
    for f in FIELDS:
        sheet[f] = ""
    sheet.to_csv(OUT / "coding_sheet_TEMPLATE.csv", index=False)
    sel["body_chars"] = [len(content[s]) for s in sel.file_url_sha16]
    sel[["trial_id", "item_id", "group", "file_url_sha16", "repo_name", "file_url", "n_bytes", "body_chars"]] \
        .rename(columns={"item_id": "frame_item_id"}).to_csv(OUT / "selection.csv", index=False)
    print(f"{len(sel)} items -> {OUT.relative_to(ROOT)}; groups {sel.group.value_counts().to_dict()}; "
          f"spec size (chars) median {int(np.median(sel.body_chars))}, max {max(sel.body_chars)}")


if __name__ == "__main__":
    main()
