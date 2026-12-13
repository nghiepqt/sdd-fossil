# Codebook v2 trial

Quick trial of the codebook v2 draft (the draft of commit a915404; later revised and frozen as `labels/codebook_v2.md`) before the team decides whether to adopt it.
Created by `src/s20_codebook_v2_trial.py` (seed 20261129).

- 20 specs (V01–V20): 10 fossil and 10 edited, drawn at random from the `llm_only` split of the coding sample, one per repository. No human had coded them before. The groups are mixed in a random order.
- `specs/Vxx.md`: spec text. The header has no URL (v2 Rule 1: decide from the spec text only).
- `coding_sheet_TEMPLATE.csv`: empty sheet. Each coder works on a copy: `coding_sheet_N.csv` (Coder 1, `C1`), `coding_sheet_T.csv` (Coder 2, `C2`).
- `selection.csv`: mapping to the sample frame (`frame_item_id`), group and URL. **Coders do not open it before they finish.**

## How to code

1. Copy the template to your own sheet and code all 20 items with the v2 draft, without discussing items with the other coder.
2. Optional UI: `python src/label_ui.py labels/v2_trial/coding_sheet_N.csv`. The UI's built-in guide shows codebook v1, so keep the draft open instead and ignore the GitHub link.
3. When both sheets are done, agreement is computed and compared with the v1 agreement on the double-coding set.

## Result (2026-12-01)

C1–C2 (Coder 1 = `N`, Coder 2 = `T`) on 20 items with the v2 draft: requirements_extent 75% agreement, κ 0.48 (bootstrap 95% CI 0.11–0.80, linear κ 0.51, AC1 0.70); implementation_extent 65%, κ 0.49 (0.16–0.77, linear 0.61, AC1 0.55); body_completeness 100% (all `complete`, κ undefined). For reference, codebook v1: double-coding set (200 items, second round) κ 0.598 / 0.60; dev set (20 items) κ 0.38 / 0.27. With 20 items the intervals overlap all of these. 11 of the 12 extent disagreements are adjacent levels, mostly substantial vs dominant near the 50% boundary. The one large gap (V10, implementation none vs dominant) concerns configuration files and project conventions in a developer-tooling spec. Under v2, implementation is rated higher than under v1 (dominant: 35–50% of items vs about 19%), as expected when a line can count for both extents.

## LLM on the trial set (2026-12-01)

GLM-5.3 (z.ai), prompt `cb2` (codebook v2 draft, `s11`), reasoning effort high, run `labels/llm/runs/v2_trial_cb2_zai_glm-5.3_effort-high_20261201T184449Z` (USD 0.40). A first attempt at effort max ran out of the 16k-token budget on V01 while reasoning (run kept as a record). 17/20 ok. V02, V09 and V15 are `schema_invalid` only because they add a `note` key (the codebook's field table lists `note`); their ratings are otherwise complete.

| κ (17 ok items) | requirements_extent | implementation_extent |
|---|---|---|
| LLM–C1 | 0.65 | 0.67 |
| LLM–C2 | 0.68 | 0.36 |
| C1–C2 (20 items) | 0.48 | 0.49 |

With all 20 items (the extra key ignored): LLM–C1 0.62 / 0.58, LLM–C2 0.55 / 0.27. Under the criterion in `labels/llm/README.md` (mean of the two LLM κ ≥ max(C1–C2 κ, 0.6)), implementation_extent fails either way (mean 0.52 on 17 items, 0.42 on 20). requirements_extent depends on the three items: 0.67 on 17 (pass), 0.58 on 20 (fail). Neither extent is a clear pass. The LLM never rates implementation higher than Coder 2 and often one level lower (substantial where Coder 2 rated dominant); it is close to Coder 1. It rated 4 of 17 items implementation `none`. With codebook v1 the same model (effort max, partial dev run, other specs) rated 8 of 9 `none`; items and effort differ, so this is only indicative. 20 items give wide intervals.

## Use of these items later

If v2 is adopted, these 20 items must be left out of the v2 test set: the coders will have seen them and may have discussed them.

## LLM with codebook v2.0 (2026-12-06)

GLM-5.3 (z.ai), prompt `cb3` (codebook v2.0, body lines numbered in the input), reasoning effort high, run `labels/llm/runs/v2_trial_cb3_zai_glm-5.3_effort-high_20261206T045415Z` (20/20 ok, USD 0.41). The human labels here were made with the earlier draft (commit a915404), so rules that changed later (interface elements, WHEN/GIVEN lines, the library default) can explain part of the gaps.

| κ (20 items) | requirements_extent | implementation_extent |
|---|---|---|
| LLM–C1 | 0.36 | 0.86 |
| LLM–C2 | 0.32 | 0.64 |
| C1–C2 | 0.48 | 0.49 |

Criterion C1–C4 (`labels/llm/README.md`): requirements fails C1–C3 (mean κ 0.34; the LLM rates `dominant` 15 points more often than the coders), passes C4. Implementation passes C1, C2 and C4 (mean κ 0.75) and fails C3 (`substantial` +13 points, `dominant` −12). Raw agreement on requirements (75% with Coder 1, 70% with Coder 2) is close to C1–C2 (75%); κ is low because most items are `dominant`. 6 of the 7 requirements gaps are `dominant` vs `substantial`; in 4 of them the LLM's Q1 share is 53–67%, near the 50% boundary.

Prompt `cb4` (same codebook; the model lists the numbers of the Q1-yes and Q2-yes lines instead of estimating counts), run `labels/llm/runs/v2_trial_cb4_zai_glm-5.3_effort-high_20261206T051043Z` (20/20 ok, USD 0.48). The listed lines match the reported shares on 19 of 20 items.

| mean κ (LLM–C1, LLM–C2) | requirements_extent | implementation_extent |
|---|---|---|
| cb3 | 0.34 (0.36 / 0.32) | 0.75 (0.86 / 0.64) |
| cb4 | 0.36 (0.60 / 0.11) | 0.68 (0.79 / 0.57) |

cb4 does not fix requirements: the LLM rates `dominant` 20 points more often than the coders (cb3: 15), mostly where Coder 2 rated `substantial`. It moves closer to Coder 1 and further from Coder 2. Implementation is lower than with cb3. With 20 items one item changes κ by about 0.05, so neither difference is clear.

**Choice for the test set (2026-12-06, before any LLM run on W001–W060):** prompt `cb3`, GLM-5.3, reasoning effort high, run once on `v2_test`. Reason: requirements is about equal under cb3 and cb4, implementation is higher under cb3, and further tuning on 20 items labelled with the earlier draft would fit noise.
