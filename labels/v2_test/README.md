# Codebook v2 test set

Double-coding set for codebook v2 (`labels/codebook_v2_draft.md`). Created by `src/s21_codebook_v2_test.py` (seed 20261203).

- 100 specs (W001–W100): 50 fossil and 50 edited, from the `llm_only` split, one per repository, in random order. The trial items (V01–V20) and their repositories are left out.
- `specs/Wxxx.md`: spec text with the Purpose section and HTML comments replaced by markers, as in the LLM input.
- `coding_sheet_TEMPLATE.csv`: empty sheet. `n_body_lines` is computed by s21; use it as the denominator of both extents. Each coder works on a copy: `coding_sheet_N.csv`, `coding_sheet_T.csv`.
- `selection.csv`: frame item, group and URL. **Coders do not open it before they finish.**

Code all items independently. Optional UI: `python src/label_ui.py labels/v2_test/coding_sheet_N.csv` (its built-in guide still shows codebook v1).
