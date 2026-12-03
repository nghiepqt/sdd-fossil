# Codebook v2 test set

Double-coding set for codebook v2.0 (`labels/codebook_v2.md`, frozen 2026-12-03 before any labelling). Created by `src/s21_codebook_v2_test.py` (seed 20261203).

- 100 specs (W001–W100): 50 fossil and 50 edited, from the `llm_only` split, one per repository, in random order. The trial items (V01–V20) and their repositories are left out.
- **Only W001–W060 are coded** (32 fossil, 28 edited; 2,659 body lines). Decided on 2026-12-03, before any labelling, to limit the workload. The order is random, so these 60 are a random subset of the 100. W061–W100 are kept as a reserve and have no row in the sheet.
- `specs/Wxxx.md`: spec text with the Purpose section and HTML comments replaced by markers, as in the LLM input.
- `specs_numbered/Wxxx.txt`: the same text with every body line numbered; the last number is `n_body_lines`. Use it when the codebook asks for a count.
- `coding_sheet_TEMPLATE.csv`: empty sheet. `n_body_lines` is computed by s21; use it as the denominator of both extents. Each coder works on a copy: `coding_sheet_N.csv`, `coding_sheet_T.csv`.
- `selection.csv`: frame item, group and URL. **Coders do not open it before they finish.**

Code all items independently. Optional UI: `python src/label_ui.py labels/v2_test/coding_sheet_N.csv` (its built-in guide still shows codebook v1).

Reporting: `body_completeness` is reported as % agreement and Gwet's AC1 (κ is undefined when both coders use one value only, as in the trial).
