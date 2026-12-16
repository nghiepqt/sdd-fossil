# Replication package: Living Specs That Do Not Live

This package reproduces every number, figure and table of the MSR 2027 Mining Challenge paper
"Living Specs That Do Not Live: Revision and Fossilization of OpenSpec Specifications in SpecMine".
It is anonymized for double-blind review.

## Data

We use **SpecMine v1.0** (July 2026 snapshot; concept DOI 10.5281/zenodo.22102779, files from Zenodo
record 22102780). The raw tables are not redistributed here. `src/fetch_data.sh` downloads the five Parquet
tables (Hugging Face mirror, byte-identical to Zenodo) and `specs.jsonl.gz` (range-extracted from the Zenodo
archive) into `data/raw/`, then checks them against `data/CHECKSUMS.txt`.

## Running

Requires Python 3.12, git, curl and about 6 GB of disk.

```bash
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -r requirements.txt
bash src/run_all.sh /path/to/scratch_dir_for_git_clones
```

`run_all.sh` fetches the data, runs every analysis in order, writes `results/numbers.json`, the figures and
tables, and regenerates `report/numbers.tex`, the LaTeX macros that every number in
`report/msr2027/paper.tex` comes from. Random draws use fixed seeds stored in `results/numbers.json`.

Four steps need the network or a paid API and are **not** re-run by `run_all.sh`; their outputs are included:
- `s17_sample_history.py collect` clones the sampled repositories (output: `data/derived/sample_history.csv`);
- `s26_creation_size.py collect` fetches the first version of edited specs (`data/derived/creation_size.csv`);
- `s27_targeted_drift.py collect` re-reads the cloned repositories for the targeted drift measure (`data/derived/targeted_drift.csv`);
- `s11_llm_label.py run` calls the LLM (raw responses under `labels/llm/runs/`).

## Where each result comes from

| Paper | Scripts | Outputs |
|---|---|---|
| Study design: cohort, flag precision/recall, renames | `s00`, `s02`, `s03` | `results/numbers.json` |
| RQ1: revisions, archive merges, fossils, CIs | `s00`, `s06`, `s07` | Fig. 3 (`rq1_*.pdf`) via `s12` |
| RQ1: born-with-placeholder bounds | `s25` | `numbers.json` |
| RQ1: repository clustering | `s01` | Fig. 4 (`repo_fossil_rate.pdf`) |
| RQ1: robustness | `s24` | `results/tables/rq1_robustness.csv` |
| RQ2: Kaplan–Meier, agent attribution | `s13`, `s14` | Fig. 5 (`rq2_time_to_first_edit.pdf`) |
| RQ2: placeholder fixes | `s17` | `data/derived/sample_history.csv` |
| RQ3: automatic features, size at creation | `s13`, `s15`, `s16`, `s26` | Table I, `results/tables/rq4.csv` |
| RQ3: repository-level code drift, content labels | `s17`, `s23` | Table I, `results/tables/labels_v2.csv` |
| RQ3: targeted drift on the spec's own code paths | `s27` | `data/derived/targeted_drift*.csv` |
| Sampling | `s04`, `s08` | `labels/sample_frame.csv` |
| Coding and agreement | `s09`, `s10`, `s20`–`s22` | `labels/` |
| LLM labelling and validation | `s11` (`evaluate`) | `labels/llm/` |
| Example fossil (Fig. 2) | `s05` | `results/example_fossil_spec.md` |

Figures and tables that did not fit in the 4-page paper are in `results/figures/` and `results/tables/`.

## Labels

- `labels/codebook_v2.md`: codebook v2.0, the classification criteria used in the paper.
- `labels/v2_test/`: the 60 human-labelled test specs (W001–W060) and both coders' sheets (`N`, `T`).
- `labels/double/`, `labels/pilot/`, `labels/calibration/`: earlier coding rounds under codebook v0/v1.
- `labels/llm/prompts/cb3.txt`: the prompt used for the reported LLM labels. Each run directory under
  `labels/llm/runs/` holds a `manifest.json` (model, settings, prompt hash, date), `labels.csv` and every raw
  response. The reported runs are the three `v2_*_cb3_zai_glm-5.3_effort-high_*` directories.

Coders are anonymized as coder 1 and coder 2 (`N` and `T` in the v2 files).

## Personal data

Spec texts come from public repositories and are copied from SpecMine unchanged. Repository names
identify public projects. Commit author names and logins are removed from the shipped
`data/derived/commit_actor_examples.csv`. Re-running `s13` rebuilds that file from the public SpecMine tables,
author columns included; the analyses themselves use only the actor class (human, agent, bot).
