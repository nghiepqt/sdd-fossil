# The Myth of the "Living" Document

LOG6309E (Intelligent DevOps of Large-Scale Software Systems), Polytechnique Montréal, Fall 2026.
An empirical study on SpecMine, a public corpus of spec-driven development artifacts.

## What this project is

In spec-driven development (SDD), developers write a Markdown *spec* that says what to build, and an
AI coding agent implements it. OpenSpec, the SDD tool with the most spec files in SpecMine, keeps one
*living spec* per capability under `openspec/specs/`. OpenSpec calls these specs the source of truth for
how the system currently behaves, and agents read them before every later change. When an archived
change created a new capability, OpenSpec (before v1.7.0) wrote a *placeholder* ("TBD - created by
archiving change … Update Purpose after archive.") into the spec's Purpose section. We call a living spec
that still holds this placeholder and was never revised a *fossil*. Our question: are living specs actually
maintained, or written once and forgotten? The full plan is in
[`proposal/proposal_v2.pdf`](proposal/proposal_v2.pdf).

## Where we are

**Status on December 17, 2026: all planned analyses have code and results, and the course report is written ([`report/project.pdf`](report/project.pdf), 9 pages, IEEE format).**
Every number below comes from [`results/numbers.json`](results/numbers.json) (LaTeX macros in `report/numbers.tex`).

**Data.**
- SpecMine v1.0 has 470,795 spec files in 73,030 repositories. Our cohort keeps the 468,163 specs that have both a commit history and content (735,667 commits); the 2,632 dropped files lack one or both. In SpecMine, OpenSpec accounts for 274,955 files (58.4%) in 8,926 repositories; the cohort keeps 273,884 of them (58.5% of the cohort).
- The placeholder flag catches all 19,651 specs that hold the archive text (recall 100.0%), and 92.2% of flagged specs hold that text.
- SpecMine histories do not follow renames (29 of 30 sampled specs match a path-only `git log`), so revision counts are lower bounds.
- OpenSpec's fix (PR #1431) shipped in v1.7.0 on 2026-07-29, after the snapshot (2026-07-11): every spec in the cohort predates it, so no tool-version split is needed.

**RQ1: what portion of living specs get revised, and how many become fossils?** (`s00`, `s06`, `s07`, `s24`, `s25`)
- Of the 72,971 OpenSpec living specs, 62.7% [62.4, 63.1] were never revised, 29.2% hold an unfilled placeholder, **19.6% (14,294) are fossils** and 9.6% kept the placeholder through a revision. Baseline: 96.7% of archived and 89.7% of delta specs were never revised.
- 68.0% of the revisions are archive merges. 17.1% of living specs (12,487) have at least one other edit (*edited*, the maintained specs); 20.1% were revised only by archive merges (*merge only*).
- Repository cluster bootstrap: CIs 3 to 8 times wider than Wilson, e.g. fossils [18.5, 20.8]. Report both.
- File age: among specs at least 90 days old, 58.0% were never revised and 16.8% are fossils.
- Repository dominance (`s24`): leaving out the 1, 10 or top-1% (61) largest repositories moves every share by at most 2.3 points. Weighting every repository equally (caps, mean of per-repository shares) raises never revised to 71.6% and fossils to 22.2%: small repositories revise less.
- Among specs born with the placeholder (`s25`): fossils are at most 63.3% [62.0, 64.5] and at least 43.7%; 31.2% kept it through a revision and 5.5% were fixed (upper bound of the fossil share, assuming no merge-only spec was fixed). The bound is wide because merge-only specs without the placeholder (10,115) were never sampled; on the edited sample, 12.4% of the specs without the placeholder at the snapshot were born with it.
- Fossils cluster by repository: among the 4,618 repositories with at least 3 living specs, 70% have a fossil rate at or below 10% or at or above 90%.

**RQ2: what characterizes maintained living specs?** (`s13`, `s14`, `s17`, `s23`)
- Kaplan–Meier: 15.0% of living specs get another edit within 30 days, 18.5% within 90 days and 21.2% within 180 days (39.7% within 90 days when archive merges count, the baseline).
- AI agents make 33.9% of the other edits and 31.7% of first edits (agent = a Co-authored-by trailer or an agent account; a lower bound).
- On the edited sample, 25.1% were born with the placeholder and 42.4% of those were fixed; 69.4% of the fills were by humans, 30.6% by agents, 8.3% in an archive commit.

**RQ3: what characterizes fossils?** (`s15`, `s17`, `s23`, `s27`)
- Against never-revised specs without a placeholder, every automatic trait differs little (Cramér's V ≤ 0.18, the largest for creation by an archive commit; size and structure: |rank-biserial| ≤ 0.05). 52.6% of fossils sit in a repository still active 30+ days after creation (47.6% of the baseline).
- On the coded sample, code drift (a code commit more than 30 days after creation, specs ≥ 60 days old): 50.6% of fossils vs 71.5% of edited specs (V 0.21).
- Targeted drift (`s27`): the same test restricted to the code paths named in the `tasks.md` of the archived changes that created the spec. Paths are linked for 62.0% of sampled fossils and 45.0% of sampled edited specs. Among aged specs with linked paths, 33.7% [25.0, 43.7] of fossils (n = 95) and 59.5% [48.8, 69.4] of edited specs (n = 84) saw a commit on those paths more than 30 days after creation (V 0.26). About two thirds of the repository-level drift among fossils (69.6% of 46) reaches the spec's own code.
- All coded fossils are complete except the Purpose section (100%, codebook v2 body completeness).

**RQ4: how do edited specs and fossils differ?** (`s16`, `s23`)
- Automatic features: spec size at the snapshot (V 0.32), creation by an archive commit (0.29) and repository activity (0.23) differ most; the ranges over the age, per-repository-cap and leave-largest-out checks are 0.29–0.33, 0.27–0.30 and 0.17–0.29. Creation by an archive commit is close to the fossil definition (the archive step writes the placeholder).
- Size at creation (`s26`): the snapshot size is partly a result of the edits (74% of edited specs grew; median 74 lines at creation, 104 at the snapshot; fossils 58). Measured on the first version, the size difference halves: V 0.15 (0.13–0.15 over the checks) against 0.33 for the snapshot size on the same specs. Edited specs start somewhat larger, but most of the snapshot gap comes from editing. First versions fetched for 11,439 of 12,487 edited specs (91.6%; the rest are 404s from deleted or private repositories); the line count matches SpecMine's on 277/277 fetched fossils.
- Spec content (codebook v2, 747 coded specs): fossils have no implementation detail more often (19.8% vs 9.1%; V 0.15, both Coder 1 and Coder 2 versions, stored under keys `N` and `T`). Requirements extent shows no difference on the 60 human-labelled specs (permutation p 0.52 and 1.0), and adding the LLM labels does not change that.

**Coding and LLM labels** (`s08`–`s11`, `s20`–`s23`; details in [`labels/README.md`](labels/README.md) and [`labels/llm/README.md`](labels/llm/README.md)).
- Sample: 374 fossils and 373 edited specs, at most 3 per repository and group.
- Codebook v1: κ 0.60 on both extents (200 double-coded specs). After a calibration session, codebook v2.0 (frozen 2026-12-03): κ 0.77 (requirements) and 0.71 (implementation) on W001–W060.
- LLM (GLM-5.3, prompt `cb3`): meets the pre-registered criterion C1–C4 (called A1–A4 in the report, where C1/C2 name the coders) for implementation_extent and fails C2 for requirements_extent, whose results therefore come from the human labels only. All 747 specs have a cb3 label (USD 17.62 for the cb3 runs, 19.15 for all z.ai runs, as stored in `raw/`).
- s17 read the git history of 681 of the 747 sample specs; 59 failed because the repository is deleted or private, 7 because the snapshot commit is gone (33 fossils, 34 edited).

**Not done yet.**
- Optional: a sample of merge-only specs without the placeholder, to narrow the RQ1 bound among specs born with the placeholder.
- `[VERIFY]` before submission: the data-use terms of the Gemini and z.ai APIs (`labels/llm/README.md`).

**Dates.** The course report is due on December 18, 2026.

## Setup

You need:
- Python 3.12;
- `bash`, `curl` and `git` (`git` for the rename check);
- optionally, a TeX Live installation to compile the proposal and the report (IEEEtran is included in `proposal/` and `report/`; you also need the `pgfgantt`, `tikz`, `listings`, `cleveref`, `microtype` and `booktabs` packages, which are all in a full TeX Live).

Run all commands from the repository root.

With [uv](https://docs.astral.sh/uv/) (recommended):

```bash
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -r requirements.txt
```

Without uv:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

`requirements.txt` pins every package that the scripts import:
- duckdb, pandas, numpy, matplotlib, scipy, statsmodels;
- pyarrow, which pandas uses for Parquet;
- lifelines, for the Kaplan–Meier analysis (`s14`).

## Getting the data

`bash src/fetch_data.sh` downloads the raw data into `data/raw/`. It skips any file that is already there. **It needs network access.**

| File | Source | Size |
|---|---|---|
| `spec_files.parquet` | Hugging Face mirror of SpecMine v1.0 (`ShyAgarwal/specmine`) | 676 MB |
| `spec_file_commits.parquet` | same | 423 MB |
| `spec_content_features.parquet` | same | 11 MB |
| `repo_trees.parquet` | same | 1.5 MB |
| `zenodo/specs.jsonl.gz` (snapshot text of every spec) | Zenodo record 22102780 (version 1.0). HTTP range requests fetch only this member of the 5.4 GB zip. | 998 MB |

**Citing the dataset.** Cite the concept DOI [10.5281/zenodo.22102779](https://doi.org/10.5281/zenodo.22102779) as "SpecMine v1.0 (July 2026 snapshot)", as the SpecMine README asks. The files come from record 22102780, the version DOI of v1.0 (checked with the Zenodo API on 2026-11-15). `fetch_data.sh` ends by checking every raw file against the SHA-256 sums in [`data/CHECKSUMS.txt`](data/CHECKSUMS.txt). Zenodo's md5 for the full `specmine.zip` is `86c8fa6249bafd220eafbdf89ca7231f`.

Disk use:
- raw data: about **2.1 GB**;
- derived data (`data/derived/`, written by the pipeline): about **0.2 GB**;
- the rename check's clones: about 15 MB.

Plan for about **2.5 GB** in total, plus about 0.6 GB for the virtual environment.

The SpecMine documentation in `data/raw/docs/` is not fetched by the script. It is optional, and is only needed to read the data dictionary and the paper:

```bash
mkdir -p data/raw/docs
for f in README.md DATA_DICTIONARY.md schema.sql; do
  curl -fsSL -o data/raw/docs/$f https://raw.githubusercontent.com/shyamagarwal13/specmine-official/main/$f
done
curl -fsSL -o data/raw/docs/arxiv_v4.pdf https://arxiv.org/pdf/2608.25202v4
```

## Running everything

```bash
source .venv/bin/activate
bash src/run_all.sh ~/specmine_clones     # the argument is where s03 clones repositories
```

`run_all.sh` runs these steps in order:

| Step | What it does | Writes |
|---|---|---|
| `fetch_data.sh` | Downloads the raw data if missing (network). | `data/raw/` |
| `s00_headline.py` | Builds the cohort and computes the headline numbers per tool and role, with Wilson CIs and file-age filters. | `numbers.json`: `cohort`, `headline`, `age_filtered`; `data/derived/openspec_living.parquet` |
| `s01_repo_fossil_dist.py` | Computes the fossil rate per repository and draws Fig. 4 of the proposal. | `repo_fossil`; `results/figures/repo_fossil_rate.pdf` |
| `s02_verify_placeholder_flag.py` | Checks SpecMine's placeholder flag against the OpenSpec placeholder text over all living specs (reads `specs.jsonl.gz`). | `placeholder_flag`; `data/derived/living_content.parquet` |
| `s03_check_renames.py` | Checks whether SpecMine's per-file history follows renames. It **clones about 30 small GitHub repositories** (blobless, network) into the folder given as argument (default `$TMPDIR/specmine_clones`, or `/tmp/specmine_clones`). | `renames`; `data/derived/rename_check.csv` |
| `s05_example_fossil.py` | Picks one example fossil with a fixed seed and anonymizes it (Fig. 2). | `results/example_fossil_spec.md` |
| `s06_revision_split.py` | Splits the revisions of living specs into archive merges and other edits (RQ1), with message-based checks and 20 random revisions for a manual check. | `revision_split`; `data/derived/living_revisions.parquet`, `data/derived/revision_split_samples.csv` |
| `s04_sample_sizes.py` | Computes the sample sizes for coding (Cochran's formula with finite-population correction). Runs after `s06`, as it needs the archive-text fossils (`s02`) and the maintained specs (`s06`). | `sample_size` |
| `s07_bootstrap.py` | Computes 95% CIs from a bootstrap over repositories (B = 1,000, fixed seed) for the RQ1 shares, next to the Wilson CIs. | `bootstrap` |
| `s08_draw_samples.py` | Draws the coding samples (fossils vs maintained specs, at most 3 per repository, fixed seed) and writes blind coding sheets. | `samples`; `labels/` |
| `s09_pilot_codebook.py` | Computes `purpose_status` and structural counts for every sampled spec, the pilot coders' agreement (codebook v0) and the taxonomy-B stop rule, and writes the codebook-v1 recheck sheet. | `pilot`; `labels/auto_features.csv`, `labels/pilot/recheck/` |
| `s10_double_agreement.py` | Agreement of the two coders on the 200 double-coded specs (raw agreement, Cohen's κ, weighted κ, Gwet's AC1). | `double` |
| `s12_rq1_figures.py` | Draws the two RQ1 figures (never revised by role; living specs by revision type and placeholder) from `numbers.json`. Runs right after `s06`. | `results/figures/rq1_*.pdf` |
| `s13_living_features.py` | One row of automatic features per living spec for RQ2–RQ4: group, who created and who edited (human / agent / bot), bulk creation, repository activity, time to first edit, spec and repository size. Needs `s06`. | `features`; `data/derived/living_features.parquet`, `data/derived/commit_actor_examples.csv` |
| `s14_rq2_maintenance.py` | RQ2: Kaplan–Meier time to the first other edit (baseline: any revision), censored at the snapshot, overall and by creator, bulk class and archive-commit creation; who makes the other edits (human / agent / bot). Needs `s13`. | `rq2`; `results/figures/rq2_time_to_first_edit.pdf` |
| `s15_rq3_fossils.py` | RQ3: fossils vs never-revised living specs without a placeholder (baseline) on repository activity, creator, bulk and archive-commit creation (Wilson CIs, χ², Cramér's V), size and structure (medians, rank-biserial), fossils in active vs inactive repositories; body length on the coded sample; the codebook v1 completeness of the double-coded specs only as a check (`complete_v1`; the v2 result is in `s23`). Needs `s13`, `s09`. | `rq3`; `results/figures/rq3_fossil_traits.pdf` |
| `s16_rq4_compare.py` | RQ4: edited vs fossil specs on eight automatic features, among them spec size at the snapshot and at creation (shares, χ², Cramér's V); merge-only specs as shares; naive baseline (never revised vs revised); robustness: specs ≥ 90 days old, at most 3 specs per repository (20 seeded draws), top 10 repositories left out. Needs `s13` and `s26` (`creation_size.csv`). | `rq4`; `results/tables/rq4.csv`, `results/figures/rq4_effect_sizes.pdf` |
| `s17_sample_history.py` | RQ2/RQ3 on the coding sample, from git history. `collect <clone_dir>` **clones the 561 sample repositories** (blobless, network, resumable; not in `run_all.sh`) and writes `data/derived/sample_history.csv`: fixed specs (placeholder in the first version, gone at the snapshot), who filled it, and code drift (a commit outside `openspec/` more than 30 days after the spec's creation, for specs ≥ 60 days old). `summarize` (in `run_all.sh`) turns the CSV into numbers. | `sample_history`; `data/derived/sample_history.csv` |
| `s18_calibration.py` | Prepares the Rule 4a calibration session: 10 short specs where the coders' implementation extents differ by 2+ levels, body lines numbered with code-element signals, an empty line sheet. Writes no labels. Not part of `run_all.sh`. | `labels/calibration/` |
| `s20_codebook_v2_trial.py` | Draws the codebook v2 trial set (V01–V20: 10 fossil, 10 edited, from `llm_only`). Run once; refuses to overwrite coder sheets, so not in `run_all.sh`. | `labels/v2_trial/` |
| `s21_codebook_v2_test.py` | Draws the codebook v2 test set (W001–W100, one spec per repository; W001–W060 coded) and counts body lines. Run once; not in `run_all.sh`, as `s20`. | `labels/v2_test/` |
| `s22_v2_test_agreement.py` | Agreement of the two coders on W001–W060 with codebook v2.0 (κ with bootstrap CI, AC1, linear κ). | `v2_test_double`; `labels/v2_test/disagreements.csv` |
| `s23_label_analysis.py` | RQ2–RQ4 on the 747 coded specs with codebook v2.0 labels (Step 7). implementation_extent and body_completeness: Coder 1 and Coder 2 versions (keys `N` and `T` in JSON/CSV outputs: each coder's labels on W001–W060, LLM on the rest). requirements_extent: the 60 human-labelled specs only, plus a sensitivity analysis with the LLM labels. Shares with Wilson and repository-bootstrap CIs; fossil vs edited by χ², Cramér's V (bootstrap CI), permutation p and rank-biserial, with the conclusion rule fixed before the first run (direction, p < 0.05, V band) and whether the requirements sensitivity analysis changes it; crosstabs with creator, bulk, archive commit, repository activity and code drift. Needs `s13`, `s17`, `s09` and the cb3 runs. | `labels_v2`; `labels/v2_labels.csv`, `results/tables/labels_v2.csv`, `results/figures/labels_extent.pdf` |
| `s24_rq1_robustness.py` | RQ1 robustness to repository dominance: the RQ1 shares with at most 1, 3 or 10 specs per repository (100 seeded draws each), as the mean of per-repository shares (bootstrap CI over repositories), and without the 1, 10 and top-1% largest repositories. Needs `s06`. | `rq1_robustness`; `results/tables/rq1_robustness.csv` |
| `s25_rq1_born_placeholder.py` | RQ1 among living specs born with the placeholder: fossils, kept through a revision, fixed. Combines the population counts of `s06` with the share of edited specs without the placeholder that were born with it (`s17` sample); merge-only specs without the placeholder are unsampled, so the result is a bound. Also checks the archive-commit flag as a proxy (not usable). Needs `s06`, `s17`. | `rq1_born_placeholder` |
| `s26_creation_size.py` | RQ4: the size of each edited living spec at creation. `collect` **fetches the first version of the 12,487 edited specs from raw.githubusercontent.com** (network, no token, resumable; not in `run_all.sh`), plus 300 fossils to check the line count against SpecMine's `n_lines`. A fossil's size at creation is its snapshot size. | `data/derived/creation_size.csv` |
| `s27_targeted_drift.py` | RQ3 targeted drift: links each sampled spec to the code paths named in the `tasks.md` of the archived changes that created it (as resolved by SpecMine), then tests code drift on those paths only (same 30-day lag and 60-day minimum age as `s17`). `link` and `summarize` are in `run_all.sh`; `collect <clone_dir>` reuses `s17`'s blobless clones (network, resumable; not in `run_all.sh`). | `targeted_drift`; `data/derived/targeted_drift_links.csv`, `data/derived/targeted_drift.csv` |
| `s19_slide_figures.py` | Slide version of the RQ2 Kaplan–Meier figure for the presentation (same data as `s14`). Not part of `run_all.sh`. | `results/figures/slides/` |
| `label_ui.py` | Local web UI for coding a sheet (v0 or v1). Not part of `run_all.sh`. | coder sheets |
| `adjudicate_ui.py` | Local web UI for resolving double-coding disagreements (codebook v1); never reads the group key. Not part of `run_all.sh`. | resolution columns of a disagreements CSV (default `labels/double/disagreements.csv`) |
| `s11_llm_label.py` | LLM labelling (export/import for Colab, run, evaluate). `run` is not part of `run_all.sh` (API calls; raw outputs are committed); `evaluate` on the cb3 test run is. See [`labels/llm/README.md`](labels/llm/README.md). | `llm_dev`, `llm_v2_test`; `labels/llm/` |
| `llm_api_cron.sh` | Hourly cron wrapper that resumed a free-tier API labelling run a few items at a time (used for the Gemini runs). Not part of `run_all.sh`. | `labels/llm/runs/` |
| `zip_range_extract.py` | Lists a remote zip with HTTP range requests and extracts one member; `fetch_data.sh` uses it for `specs.jsonl.gz`. | `data/raw/zenodo/` |
| `make_macros.py` | Turns `numbers.json` into LaTeX macros. | `proposal/numbers.tex`, `report/numbers.tex` |

A full run took **about 3 minutes** (wall clock, on 2026-11-15) on the machine it was measured on (20 cores, 16 GB RAM, Linux, data already downloaded). This includes the `s03` clones over the network. It was measured before `s13` and later steps were added and has not been re-measured. Downloading the data adds the transfer time for about 2.1 GB.

After the run, `git diff results/numbers.json` should show only the known differences below. Anything else: tell the team before using any number.

Known differences between runs (only the `renames` one can reach `numbers.tex`):
- `placeholder_flag.flag_only_examples`: the list shows the 15 most frequent flagged Purpose texts. Texts with the same count (the last ones have 6) can swap in or out from one run to the next.
- `repo_fossil.k*.mean` (seen for k = 1, 3, 5 and 10) can differ in the 16th to 17th digit (floating-point summation order).
- `renames` (s03) clones about 30 GitHub repositories at run time. A repository deleted or made private since the last run drops out of the check (seen on 2026-11-26: 28 of 30 cloned), which changes the rename counts and their macros. Keep the committed values unless the change is understood.
- The figure PDFs carry no creation date (`metadata={"CreationDate": None}`), so a re-run leaves them byte-identical.

If a new experiment adds numbers that must be exactly reproducible, make the script deterministic (add a tie-breaker to every sort, round stored values) and update this list.

To compile the proposal:

```bash
cd proposal
pdflatex proposal_v2 && bibtex proposal_v2 && pdflatex proposal_v2 && pdflatex proposal_v2
```

To compile the report (reads `report/numbers.tex` and the figures in `results/figures/`):

```bash
cd report
latexmk -pdf project.tex
```

## Repository map

| Path | Content |
|---|---|
| `src/` | The pipeline: `run_all.sh`, `fetch_data.sh`, `s00`–`s27`, `make_macros.py`, shared helpers in `common.py`, and the local coding and adjudication UIs. |
| `data/raw/` | SpecMine tables and the spec text. Not in git; fetched; read-only. |
| `data/derived/` | Tables derived by the pipeline. The `.parquet` files are not in git (regenerate them with `run_all.sh`); small text outputs are. |
| `results/` | `numbers.json` (every number we use), `figures/`, `tables/` and the example spec excerpt. |
| `proposal/` | `proposal_v2.tex/.pdf` (the current direction document), `response_to_comments.md`, `open_issues.md`, `instructor_comments.pdf` (the submitted proposal with the instructor's comments), and the older `proposal.tex`. |
| `report/` | The course report: `project.tex`, `project.pdf`, `project.bib`, and the generated `numbers.tex`. |
| `labels/` | Sample frame, codebooks (v1 in [`labels/README.md`](labels/README.md), v2.0 in `labels/codebook_v2.md`), human coding sheets, and LLM prompts, runs and raw outputs (`labels/llm/`). |
| `notes/` | Design notes written before a decision, e.g. the LLM agreement threshold. |

## Rules of the repo

- **No hand-typed numbers.** Every number in a paper comes from `results/numbers.json`, through `src/make_macros.py` and the generated `numbers.tex` (e.g. `\pctFossil`). A new number needs a script that writes it to `numbers.json`.
- **`data/raw/` is read-only.** Write everything derived to `data/derived/` or `results/`.
- **Fixed random seeds** for every sample (e.g. `SEED` in `s03` and `s05`), and pinned package versions.
- **Dataset version.** The dataset is **SpecMine v1.0 (July 2026 snapshot)**. There is no v1.1 of the full dataset. The docs in `data/raw/docs/` say "v1.1" because they describe the 500-repository sample.
- **Human labels belong to the students.** Scripts may prepare coding sheets and compute agreement, but never fill in human labels.
- **Claims.** This is a characterization study: we report associations, not causes.

## Key definitions

Same wording as `proposal/proposal_v2.tex`.

- **Spec:** a Markdown file, written before or alongside the code, that describes what a system should do.
- **Living spec:** a spec in `openspec/specs/`. Each one describes how one capability of the system currently behaves and is meant to be updated whenever an archived change affects that capability.
- **Revision:** a commit that touches the file after its creation commit.
- **Archive merge:** a revision written by OpenSpec's archive step (a commit that also creates a file under `changes/archive/`). It follows automatically from archiving a change, so it says little about whether anyone chose to maintain the spec; other edits are deliberate.
- **Placeholder:** the text `TBD - created by archiving change <name>. Update Purpose after archive.` Before v1.7.0, OpenSpec wrote it into the Purpose section of a new capability's spec. In the data, this is SpecMine's `has_unfilled_placeholder` flag at the snapshot.
- **Fossil:** a living spec whose snapshot content holds an unfilled placeholder and that has zero revisions.

Automatic features (`s13`; team defaults of 2026-11-26):

- **Groups (RQ4):** *fossil*; *never_no_placeholder* (never revised, no placeholder; the RQ3 baseline); *merge_only* (revised only by archive merges); *edited* (at least one other edit; the maintained specs).
- **Actor of a commit:** *agent* if a `Co-authored-by` trailer, the author login or the author name names a known AI coding agent (Claude, Copilot, Cursor, Codex, Gemini, Devin, Kilo Code, …; `AGENT_RE` in `s13`) or the author name contains the word "agent"; otherwise *bot* if the author type is `Bot` or the login/name ends in `[bot]`; otherwise *human*. An agent that leaves no trace in the commit counts as human, so the agent share is a lower bound.
- **Bulk creation:** the number of living specs of the repository created in the same commit (classes 1, 2–4, 5–9, 10+).
- **Active repository:** the repository was pushed at least 30 days after the spec was created (`repo_pushed_at`). Undefined for specs younger than 30 days at the snapshot.
- **Dates:** author dates. Time to the first other edit is censored at the snapshot (2026-07-11).
