# LLM labelling (codebook v1)

Produced by `src/s11_llm_label.py`. Decision of 2026-11-23: run the LLM labelling even though human
double coding did not reach the planned κ ≥ 0.6, and use coder **tran (T)** as the reference coder.

## Design

| Set | Items | Reference | Use |
|---|---|---|---|
| dev | 20 pilot items T coded with v1 (`pilot/recheck`, `pilot/recheck2`) | T | prompt tuning only |
| test | 200 double-coding items (D001–D200) | T, and N for comparison | held-out evaluation; never tune on it |
| rest | 517 `llm_only` items | none | labelled with the frozen prompt after the test evaluation |

- **Reporting.** For the test set, report three pairs: LLM–T, LLM–N and N–T (raw agreement, Cohen's κ, linear-weighted κ for the extents, Gwet's AC1), plus per-class precision and recall against T. N–T is the human ceiling the LLM is compared with.
- **Reference coder.** T was chosen after double coding showed low agreement between N and T on the extents (`results/numbers.json`, section `double`), because T wrote a rationale for every item and the team judged T the more experienced coder. The report states this choice and when it was made. LLM–N is reported alongside, so readers can see how much the conclusion depends on it.
- **Threshold.** κ ≥ 0.6 against T on the test set stays the bar for using the `rest` labels in the analysis. Below it, `rest` labels are reported as exploratory only. (Proposal by the agent, to be confirmed by the team.)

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

Run v2 on dev:
1. `python src/s11_llm_label.py export --prompt v2 --splits dev` → `colab/inputs_v2.jsonl`; upload it to `MyDrive/sdd-fossil-llm/`.
2. In `colab/label_ollama.ipynb`, keep `PROMPT = "v2"`, set `CHOICE`, Run all. Output: `outputs_v2_<model>[_think-<level>].jsonl` (one outputs file per prompt version, model and reasoning setting).
3. `python src/s11_llm_label.py import --file labels/llm/colab/outputs_v2_<model>.jsonl`, then `evaluate --run dev_v2_...`.
4. If v2 is frozen: re-export with `--splits dev test rest` and run all items. Temperature 0 and a fixed seed should reproduce the dev labels, but GPU runs are not guaranteed to be bit-identical, so the dev run that is reported is the one from the final full run.
- `s11` also keeps an Anthropic backend (`--provider anthropic`), not used for now.

## Files

- `prompts/<version>.txt`: exact system prompt.
- `colab/label_ollama.ipynb`: Colab notebook for open-weight runs; `colab/outputs_<model>.jsonl`: its append-only output log (session headers + one line per call).
- `runs/<run_id>/manifest.json`: model, effort, prompt hash, SDK version, date, item list, batch ID.
- `runs/<run_id>/raw/<item>.json`: every raw API response (or the error).
- `runs/<run_id>/labels.csv`: parsed labels, with `status` (ok / refusal / max_tokens / invalid_json / error).
