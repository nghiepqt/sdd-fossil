#!/usr/bin/env bash
# Re-run every analysis end to end from the raw SpecMine tables, then rebuild the LaTeX macros.
# Usage: bash src/run_all.sh [scratch_dir_for_git_clones]
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-python}
SCRATCH=${1:-${TMPDIR:-/tmp}/specmine_clones}
bash src/fetch_data.sh
$PY src/s00_headline.py
$PY src/s01_repo_fossil_dist.py
$PY src/s02_verify_placeholder_flag.py
GIT_TERMINAL_PROMPT=0 $PY src/s03_check_renames.py "$SCRATCH"
$PY src/s05_example_fossil.py
$PY src/s06_revision_split.py
$PY src/s12_rq1_figures.py    # needs s00 and s06; reads numbers.json only
$PY src/s04_sample_sizes.py    # needs s02 and s06
$PY src/s07_bootstrap.py
$PY src/s24_rq1_robustness.py   # needs s06 (RQ1 robustness: repository dominance)
$PY src/s08_draw_samples.py
$PY src/s09_pilot_codebook.py   # needs s08 and the two pilot coder sheets
$PY src/s10_double_agreement.py   # needs the two double-coding sheets
$PY src/s13_living_features.py   # needs s06 (living_revisions.parquet)
$PY src/s14_rq2_maintenance.py   # needs s13
$PY src/s15_rq3_fossils.py       # needs s13, s08/s09 (sample frame, auto features) and the double-coding sheets
$PY src/s16_rq4_compare.py       # needs s13 and data/derived/creation_size.csv (made by: s26_creation_size.py collect; network, not re-run here)
$PY src/s17_sample_history.py summarize   # reads data/derived/sample_history.csv (made by: s17 collect <clone_dir>)
$PY src/s25_rq1_born_placeholder.py   # needs s06 and s17 (RQ1 among specs born with the placeholder)
$PY src/s27_targeted_drift.py link   # needs s13 (RQ3 targeted drift: code paths linked to each sampled spec)
$PY src/s27_targeted_drift.py summarize   # reads data/derived/targeted_drift.csv (made by: s27 collect <clone_dir>)
# Codebook v2.0. s20/s21 drew the trial and test sets once; they refuse to overwrite the coder sheets, so they
# are not re-run here. LLM runs (s11 run) are API calls and are not repeated; their raw outputs are committed.
$PY src/s22_v2_test_agreement.py   # needs the two v2 test coder sheets
(cd src && $PY s11_llm_label.py evaluate --run v2_test_cb3_zai_glm-5.3_effort-high_20261206T053027Z)
$PY src/s23_label_analysis.py      # needs s13, s17 (sample_history.csv), s09 (auto_features) and the cb3 runs
$PY src/make_macros.py
