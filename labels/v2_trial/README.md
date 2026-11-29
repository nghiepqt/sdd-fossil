# Codebook v2 trial

Quick trial of the codebook v2 draft (`labels/codebook_v2_draft.md`) before the team decides whether to adopt it.
Created by `src/s20_codebook_v2_trial.py` (seed 20261129).

- 20 specs (V01–V20): 10 fossil and 10 edited, drawn at random from the `llm_only` split of the coding sample, one per repository. No human had coded them before. The groups are mixed in a random order.
- `specs/Vxx.md`: spec text. The header has no URL (v2 Rule 1: decide from the spec text only).
- `coding_sheet_TEMPLATE.csv`: empty sheet. Each coder works on a copy: `coding_sheet_N.csv`, `coding_sheet_T.csv`.
- `selection.csv`: mapping to the sample frame (`frame_item_id`), group and URL. **Coders do not open it before they finish.**

## How to code

1. Copy the template to your own sheet and code all 20 items with the v2 draft, without discussing items with the other coder.
2. Optional UI: `python src/label_ui.py labels/v2_trial/coding_sheet_N.csv`. The UI's built-in guide shows codebook v1, so keep `codebook_v2_draft.md` open instead and ignore the GitHub link.
3. When both sheets are done, agreement is computed and compared with the v1 agreement on the double-coding set.

## Use of these items later

If v2 is adopted, these 20 items must be left out of the v2 test set: the coders will have seen them and may have discussed them.
