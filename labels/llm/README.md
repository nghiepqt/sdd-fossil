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
- `s11` also keeps an Anthropic backend (`--provider anthropic`), not used for now.

## Files

- `prompts/<version>.txt`: exact system prompt.
- `colab/label_ollama.ipynb`: Colab notebook for open-weight runs; `colab/outputs_<model>.jsonl`: its append-only output log (session headers + one line per call).
- `runs/<run_id>/manifest.json`: model, effort, prompt hash, SDK version, date, item list, batch ID.
- `runs/<run_id>/raw/<item>.json`: every raw API response (or the error).
- `runs/<run_id>/labels.csv`: parsed labels, with `status` (ok / refusal / max_tokens / invalid_json / error).
