# Codebook v2 test set

Double-coding set for codebook v2.0 (`labels/codebook_v2.md`, frozen 2026-12-03 before any labelling). Created by `src/s21_codebook_v2_test.py` (seed 20261203).

- 100 specs (W001–W100): 50 fossil and 50 edited, from the `llm_only` split, one per repository, in random order. The trial items (V01–V20) and their repositories are left out.
- **Only W001–W060 are coded** (32 fossil, 28 edited; 2,659 body lines). Decided on 2026-12-03, before any labelling, to limit the workload. The order is random, so these 60 are a random subset of the 100. W061–W100 are kept as a reserve and have no row in the sheet.
- `specs/Wxxx.md`: spec text with the Purpose section and HTML comments replaced by markers, as in the LLM input.
- `specs_numbered/Wxxx.txt`: the same text with every body line numbered; the last number is `n_body_lines`. Use it when the codebook asks for a count.
- `coding_sheet_TEMPLATE.csv`: empty sheet. `n_body_lines` is computed by s21; use it as the denominator of both extents. Each coder works on a copy: `coding_sheet_N.csv` (Coder 1, `C1`), `coding_sheet_T.csv` (Coder 2, `C2`).
- `selection.csv`: frame item, group and URL. **Coders do not open it before they finish.**

Code all items independently. Optional UI: `python src/label_ui.py labels/v2_test/coding_sheet_N.csv` (its built-in guide still shows codebook v1).

Reporting: `body_completeness` is reported as % agreement and Gwet's AC1 (κ is undefined when both coders use one value only, as in the trial).

## Result (2026-12-05)

`src/s22_v2_test_agreement.py` (section `v2_test_double` of `results/numbers.json`; `disagreements.csv` lists the 17 items with a differing field, not resolved). C1–C2 (Coder 1 = `N`, Coder 2 = `T`) on W001–W060, codebook v2.0:

| Field | Agreement | κ (bootstrap 95% CI) | linear κ | AC1 |
|---|---|---|---|---|
| requirements_extent | 92% | 0.77 (0.56–0.95) | 0.74 | 0.91 |
| implementation_extent | 80% | 0.71 (0.56–0.84) | 0.78 | 0.74 |
| body_completeness | 98% | n/a (Coder 1 used one value) | – | 0.98 |

All 60 items are specs for both coders. Of the 17 extent gaps, 14 are adjacent levels; the 3 larger gaps are W005 (requirements none vs substantial), W029 and W035 (implementation none vs substantial). Codebook v1 on the double-coding set (200 items, other specs): κ 0.60 / 0.60, agreement 86% / 71%. Items and codebook differ, so the comparison is indicative only.

## LLM labels (2026-12-06)

GLM-5.3 (z.ai), prompt `cb3`, reasoning effort high, one run on W001–W060 after tuning on V01–V20 only (choice recorded in `labels/v2_trial/README.md` before the run): `labels/llm/runs/v2_test_cb3_zai_glm-5.3_effort-high_20261206T053027Z` (60/60 ok, USD 1.17). Section `llm_v2_test` of `results/numbers.json`.

| | requirements_extent | implementation_extent |
|---|---|---|
| κ LLM–C1 | 0.60 | 0.72 |
| κ LLM–C2 | 0.67 | 0.62 |
| mean κ LLM | 0.63 | 0.67 |
| κ C1–C2 | 0.77 | 0.71 |
| agreement LLM–C1 / LLM–C2 / C1–C2 | 87% / 88% / 92% | 80% / 73% / 80% |
| AC1 LLM–C1 / LLM–C2 / C1–C2 | 0.85 / 0.87 / 0.91 | 0.74 / 0.65 / 0.74 |
| C1 mean κ ≥ 0.60 | pass | pass |
| C2 mean κ ≥ κ C1–C2 − 0.10 | **fail** (0.63 < 0.67) | pass (0.67 ≥ 0.61) |
| C3 level shares within 10 points | pass (max 3.3) | pass (max 8.3) |
| C4 fossil vs edited agreement within 0.15 | pass (0.83 vs 0.93) | pass (0.73 vs 0.80) |
| **criterion met** | **no** | **yes** |

By the criterion fixed on 2026-12-05: LLM labels for implementation_extent can extend the human labels to the other specs; LLM labels for requirements_extent are exploratory only.
