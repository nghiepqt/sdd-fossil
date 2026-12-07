# LLM labelling (codebook v1)

Produced by `src/s11_llm_label.py`. The LLM is evaluated against **both human coders, N (nghiep) and T (tran)**,
as a third coder (team decision of 2026-11-28).

## Design

| Set | Items | Reference | Use |
|---|---|---|---|
| dev | 20 pilot items both coders coded with v1 (`pilot/recheck`, `pilot/recheck2`) | N and T | prompt tuning only |
| test | 200 double-coding items (D001–D200) | N and T | held-out evaluation; never tune on it |
| rest | 517 `llm_only` items | none | labelled with the frozen prompt after the test evaluation |

- **Reporting.** For each split, `evaluate` reports four pairs: LLM–N, LLM–T, N–T, and LLM–consensus (raw agreement, Cohen's κ, linear-weighted κ for the extents, Gwet's AC1), plus per-class precision and recall for every LLM pair. N–T is the human agreement the LLM is compared with.
- **Both coders as reference.** Neither coder is treated as ground truth. The LLM counts as a third coder: it should agree with each human about as well as the two humans agree with each other (N–T on the test set: κ 0.60 on both extents, `results/numbers.json`, section `double`).
- **Consensus items (secondary view).** Per field, the items where N and T gave the same label, scored against that shared label. This gives cleaner per-class precision and recall, but the subset leans towards easy items, so it is reported next to the pairwise results, not instead of them.
- **Threshold.** On the test set, for each extent, the mean of κ LLM–N and κ LLM–T must be at least the human κ N–T **and** at least 0.6: the LLM then agrees with the coders as well as they agree with each other, so it can stand in for one of them, and the floor keeps the bar from dropping when human agreement is low (`criterion` in the output; team decision of 2026-11-28, replacing the agent's first proposal of κ ≥ 0.6 against each coder). Below it, `rest` labels are reported as exploratory only. Both pairwise κ are always reported, so a model that matches one coder much better than the other stays visible.
- **Threshold for codebook v2.0 (team decision of 2026-12-05, before any LLM run on `v2_test`).** Replaces the threshold above for v2 labels; reasons and references in `notes/llm_agreement_threshold.md`. On `v2_test` (W001–W060), for each extent, all four must hold (`criterion` in the output):
  - C1: mean of κ LLM–N and κ LLM–T ≥ 0.60;
  - C2: that mean ≥ κ N–T − 0.10 (κ N–T 0.77 / 0.71, so ≥ 0.67 for requirements, ≥ 0.61 for implementation);
  - C3: for every level, the LLM's share of items differs from the mean share of N and T by at most 10 percentage points;
  - C4: the mean raw agreement of the LLM with N and T differs by at most 0.15 between fossil and edited items.
  Prompts and models are tuned on `v2_trial` (V01–V20) only; the chosen setup runs once on `v2_test`. Main results on the extents come from the human labels; LLM labels for the other specs extend them.
  Result (2026-12-06, GLM-5.3, prompt `cb3`): implementation_extent meets C1–C4 (mean κ 0.67); requirements_extent fails C2 (mean κ 0.63 < 0.67) and passes C1, C3, C4. Details in `labels/v2_test/README.md`.
- **Use of the v2 LLM labels (team decision of 2026-12-06, after the test result and before any further analysis).** The criterion result stands: requirements_extent is not met. The criterion is not changed after the result.
  1. All findings on requirements_extent come from the 60 human-labelled specs (W001–W060). The report gives the result next to the threshold, with raw agreement and AC1 (87–88% and 0.85–0.87 for the LLM against 92% and 0.91 between the coders), because most items are `dominant` and κ is low under such skew.
  2. The LLM labels for requirements_extent are used only in a sensitivity analysis, reported as a deviation from the plan: the analysis is repeated with the LLM-labelled specs added, and the report says whether the conclusions change.
  The implementation_extent LLM labels meet the criterion and extend the human labels as planned. Prediction-powered inference was considered and not adopted.
- **v2 labels for the remaining specs (2026-12-06).** Split `v2_rest`: the 437 `llm_only` specs without a cb3 label (V01–V20 and W001–W060 are labelled by their own cb3 runs; W061–W100 are included). Run `runs/v2_rest_cb3_zai_glm-5.3_effort-high_20261206T070601Z`, same setup as on the test set (GLM-5.3, `cb3`, effort high). First pass: 422 ok, 12 `max_tokens` (16,000 tokens used up while reasoning) and 3 `schema_invalid`; 13 of the 15 were edited specs, mostly long ones, so leaving them out would bias the sample. The 15 were re-sent once with max_tokens 32,000 (`--retry-failed`; earlier attempts kept in `raw_failed/`, the old setting in `settings_history` of the manifest, the value per item in `raw/<item>.json`) and all came back ok. Result: 437/437 ok, USD 11.13 in total.
- **v2 labels for the pilot and double-coding specs (team decision of 2026-12-06).** Without them only 517 of the 747 sample specs (259 fossil, 258 edited) had v2 labels, below the planned ±5% sample size. Split `v2_pilot_double`: the 30 pilot and 200 double-coding specs (P01–P30, D001–D200; 115 fossil, 115 edited), which have human labels under codebook v1 only. Text from the same source as `v2_rest` (snapshot content, `living_content.parquet`), not from the v1 `specs/` folders. Run `runs/v2_pilot_double_cb3_zai_glm-5.3_effort-high_20261206T230800Z`, same setup as `v2_rest` (GLM-5.3, `cb3`, effort high, same prompt sha256). First pass: 229 ok, 1 `max_tokens` (D115), re-sent once with max_tokens 32,000 (`--retry-failed`) and ok. Result: 230/230 ok, USD 4.91 stored in `raw/`. Two run incidents: (1) the run was stopped and resumed twice (no item lost: each stop came after a stored item); (2) for a few minutes two resumed processes ran at once, so D110–D112 (and possibly D113) were sent twice; `raw/` keeps the later response, and the stored cost misses the earlier calls (at most about USD 0.10). Read timeouts on D110 and D148 were retried automatically.
  - With this run all 747 sample specs have a cb3 label (trial 20, test 60, rest 437, pilot/double 230). All are `is_spec` true.
  - Sanity check only (different codebooks, not an agreement result): on D001–D200 the v1 human labels also mark all 200 as specs, and `body_completeness` matches in 197/200 items for N and 196/200 for T; the differences are human `skeletal` vs LLM `complete`.

## Model input and settings

- Spec text without the item header, without the Purpose section (Rule 1; also keeps the model blind to the group), with HTML comments replaced by a marker (Rule 4b).
- System prompt = task instructions + codebook v1 copied verbatim from `labels/README.md` (sections "Codebook v1" to "Sheet format"). Saved per version in `prompts/<version>.txt`; the script refuses to overwrite a version with different text.
- **Provider: Gemini via Google AI Studio (decision of 2026-11-23, free tier).** Temperature 0, fixed seed, JSON output constrained by a JSON schema. The exact model name and the `model_version` returned by the API are stored for every item. Requests go one at a time under a requests-per-minute cap; a run stopped by the daily quota is continued with `--resume`.
- Free-tier terms may allow the provider to use submitted data to improve its products. The specs are public GitHub files, so the risk is low, but the report should say which tier was used. [VERIFY the current Gemini API terms before the final report.]
- **Open-weight run on Colab (decision of 2026-11-23).** The free Gemini tier proved unusable at scale: Gemini 4 Hydrogen stopped after 15 dev items on its daily quota, and the Flash and Gemma API models returned 503 (overloaded) or hung for hours. The main run therefore uses an open-weight model, `google/gemma-4-12B-it-qat-q4_0-gguf` (Google's 4-bit QAT build, Apache-2.0), served by Ollama on a Colab T4 GPU. This also helps reproducibility: the weights are pinned by their Ollama digest, which is recorded in every session header. Settings: temperature 0, fixed seed, output constrained by the same JSON schema, no thinking trace, context 8k/16k/40k tokens by item length (a truncated prompt is retried at the next size). The prompt is identical to the Gemini runs (same sha256).
  1. `python src/s11_llm_label.py export` writes `colab/inputs_v1.jsonl` (all 737 items; git-ignored, re-created by the command).
  2. Upload it to `MyDrive/sdd-fossil-llm/` and run `colab/label_ollama.ipynb` (Runtime: T4 GPU, Run all; re-run all to resume after a disconnect).
  3. Download `outputs_<model>.jsonl` into `colab/` (committed: it holds every raw response) and run `python src/s11_llm_label.py import --file labels/llm/colab/outputs_<model>.jsonl`, which creates one run folder per split.
  4. `python src/s11_llm_label.py evaluate --run <dev or test run_id>`.
- A blocked item (safety filter, max tokens) is stored as missing; there is no fallback to another model.

## Prompt versions

| Version | Task text and schema | Status |
|---|---|---|
| v1 | `TASK_V1`, `SCHEMA` in `s11` | Gemma 4 12B run on all 737 items (`colab/outputs_gemma-4-12B-it-qat-q4-0-gguf.jsonl`). Dev against T: requirements_extent κ 0.00 (75% agreement), implementation_extent κ 0.04 (25%). The model rated 580 of 717 test+rest items implementation `none`, with the rationale "the body consists of SHALL statements and scenarios": it classified lines by form, not by Rule 4 / 4a. The test split has **not** been evaluated. |
| v2 | `TASK_V2`, `SCHEMA_V2` | Same frozen codebook v1. The task text restates Rules 4 and 4a (a SHALL or THEN line is classified by content; reminders of what the codebook already counts as implementation; no new rules). The schema makes the model quote the implementation lines (`implementation_lines`) and compute both shares before rating, and the ratings must agree with the counts. To be run on dev first. |

Tuning stays on dev. The test split is evaluated once, with the prompt that is frozen after dev. The recheck labels (`pilot/recheck`, `pilot/recheck2`) were made only to check the codebook (team, 2026-11-23). They serve here as a tuning signal and are never reported as human coding. The human labels of the study are the double-coding sheets (`double/`), so only the test evaluation (`numbers.json`, `llm_test`) is reported; `llm_dev` is internal. Known noise in the dev labels: the 10 recheck-1 items were coded before Rules 4a and 4b existed (e.g. P12 counts `@trace` comments that the model never sees).

**Reasoning models on Colab (2026-11-23).** Gemma ran with reasoning off. Gemini 4 Hydrogen, which used about 3,600 reasoning tokens per item, reached 67% agreement with T on implementation_extent (κ 0.57) on the 15 dev items it labelled with v1, against 33% (κ 0.17) for Gemma with v2 and 47% (κ 0.30) for N–T. The paid API is the fallback; the next candidates are open-weight reasoning models that fit a Colab T4 (16 GB, High-RAM on): `gpt-oss:20b` with reasoning `medium`, then `qwen3:14b` with thinking on. The notebook selects one with `CHOICE`; the reasoning setting is part of the outputs file name and of the run_id (`_think-<level>`), and the reasoning trace is stored with every output (`thinking` in `raw/<item>.json`). Each candidate is run on dev first and compared with the numbers above.

Dev results with prompt v2 (implementation_extent against T, on the 14 dev items that every model labelled): `gpt-oss:20b` (reasoning medium) 36%, κ 0.17; `qwen3:14b` (thinking) 36%, κ 0.15; Gemma 4 12B 36%, κ 0.18; Gemini 4 Hydrogen (v1) 64%, κ 0.53. All three open-weight models rate about two thirds of the dev items `none`; their reasoning traces read SHALL lines that name internal parts as requirements (Rule 4a). Reasoning did not change this, and gpt-oss took 1-5 minutes per item on a T4 (P17 ran out of its 16k-token budget while reasoning). Conclusion: open-weight models of this size are not used for the main labelling; the report mentions this model selection on dev.

**Dev with both coders (2026-11-28).** The dev comparisons above were made against T only. Gemini 4 Hydrogen (v1, now 20/20 dev items) against both coders: implementation_extent κ 0.37 with N and 0.61 with T (N–T on dev: 0.27); requirements_extent κ 0.04 with N and 0.52 with T (N–T: 0.38). Dev is small and its N labels are recheck labels made partly before Rules 4a/4b, so these numbers only steer the model choice; the reported evaluation is the test split.

Run v2 on dev:
1. `python src/s11_llm_label.py export --prompt v2 --splits dev` → `colab/inputs_v2.jsonl`; upload it to `MyDrive/sdd-fossil-llm/`.
2. In `colab/label_ollama.ipynb`, keep `PROMPT = "v2"`, set `CHOICE`, Run all. Output: `outputs_v2_<model>[_think-<level>].jsonl` (one outputs file per prompt version, model and reasoning setting).
3. `python src/s11_llm_label.py import --file labels/llm/colab/outputs_v2_<model>.jsonl`, then `evaluate --run dev_v2_...`.
4. If v2 is frozen: re-export with `--splits dev test rest` and run all items. Temperature 0 and a fixed seed should reproduce the dev labels, but GPU runs are not guaranteed to be bit-identical, so the dev run that is reported is the one from the final full run.
- `s11` also keeps an Anthropic backend (`--provider anthropic`), not used for now.

**Z.ai backend (`--provider zai`, added 2026-11-29, not yet run).** Candidate replacement for Gemini 4 Hydrogen, which needs a reasoning model and was blocked by the free-tier quota. Models: `glm-5.3-flash` (USD 0.15 / 0.03 cached / 0.50 per 1M input/output tokens) and `glm-5.3` (1.4 / 0.26 / 4.4). Prices are from docs.z.ai, read 2026-11-29, and stored in each manifest. Estimates for v1 on dev (20 items): about USD 0.04 for Flash and 0.37 for GLM-5.3, assuming 3,500 reasoning and output tokens per item, like Hydrogen. All 737 items: about USD 2–4 for Flash and 18–40 for GLM-5.3.
- Key in `ZAI_API_KEY` (`.env`). Endpoint in `ZAI_BASE_URL`: pay-as-you-go `https://api.z.ai/api/paas/v4` (default) or Coding Plan `https://api.z.ai/api/coding/paas/v4`.
- Differences from Gemini, to be reported: thinking cannot be disabled, only `reasoning_effort` set (`--effort low|high|max`; the API default is max, and the run_id carries `_effort-<level>`); no seed, so greedy decoding (`do_sample: false`) is used instead; only `json_object` output, so the JSON schema is checked client-side and a violation is stored as `schema_invalid`.
- Cost guards: `--budget-usd` is required, and the run stops before any call whose worst-case cost (its input plus `max_tokens` of output) could exceed the budget. The budget is counted across `--resume` from the `cost_usd` stored per item. `--dry-run` prints an expected and a worst-case cost. `--limit N` is for smoke tests. A billed failure (`max_tokens`, `schema_invalid`, `invalid_json`) is not re-sent on resume unless `--retry-failed` is given. There are at most 3 attempts on 429, 5xx or network errors. A 401/402/403 or a balance error stops the run. The response is streamed, so a long reasoning phase does not hit the read timeout after it was billed.
- Smoke tests (2026-11-29, `glm-5.3-flash`, dev P01–P04). Usage arrives in the last stream chunk, and `completion_tokens` includes `completion_tokens_details.reasoning_tokens`, so the cost is computed from the API's own counts. (1) Effort `high` with the prompt alone: the model invented its own keys, from the coding-sheet columns, because `json_object` mode does not pass the schema. The schema is therefore appended to the system message (`ZAI.system_with_schema`; hash in `system_sent_sha256`). (2) Effort `high` with the schema: about 200 reasoning tokens, and `implementation_extent` was missing. (3) Effort `max`: 3/3 ok, 580–5,800 reasoning tokens, USD 0.0054 for 3 items. These runs stay in `runs/` as a record; they are not dev results. No cache hits were seen (`cached_tokens` 0).
- **Dev, `glm-5.3-flash`, effort max, prompt v1 (2026-11-29, run `dev_v1_zai_glm-5.3-flash_effort-max_20261129T210352Z`).** 19/20 ok; P17 hit `max_tokens` after about 16k reasoning tokens. Cost USD 0.059; median 2,284 reasoning tokens per item; about 20 minutes. implementation_extent: κ 0.05 with N and 0.11 with T (Hydrogen on dev: 0.37 and 0.61; N–T: 0.27). requirements_extent: κ 0.00 with both. Flash rated 15 of 19 items implementation `none`, against 8 of 20 for Hydrogen: the same form-over-content failure as the open-weight models. Flash is not used for the main labelling.
- Order: `--limit 1` smoke test, then dev with Flash, compared with Hydrogen on dev; GLM-5.3 on dev only if Flash is clearly worse. [VERIFY z.ai's API data-use terms before the final report.]

```bash
python src/s11_llm_label.py run --split dev --provider zai --model glm-5.3-flash --effort high --dry-run
python src/s11_llm_label.py run --split dev --provider zai --model glm-5.3-flash --effort high --budget-usd 0.5 --limit 1
python src/s11_llm_label.py run --resume <run_id> --budget-usd 0.5
python src/s11_llm_label.py evaluate --run <run_id>
```

## Files

- `prompts/<version>.txt`: exact system prompt.
- `colab/label_ollama.ipynb`: Colab notebook for open-weight runs; `colab/outputs_<model>.jsonl`: its append-only output log (session headers + one line per call).
- `runs/<run_id>/manifest.json`: model, effort, prompt hash, SDK version, date, item list, batch ID.
- `runs/<run_id>/raw/<item>.json`: every raw API response (or the error).
- `runs/<run_id>/labels.csv`: parsed labels, with `status` (ok / refusal / max_tokens / invalid_json / error).
