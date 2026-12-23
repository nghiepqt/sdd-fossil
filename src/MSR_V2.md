# MSR analysis

From the replication root with the pinned environment active, run the following commands.
The first command needs network access only if the checked raw inputs are missing.

    bash src/fetch_data.sh
    bash src/run_msr_v2.sh
    python src/msr_v2_checks.py
    python src/msr_review_figure.py

The July 11, 2026 crawl endpoint is inclusive. We count UTC calendar days.
The MSR workflow recomputes revision, age, activity and timing measures from raw data.
It writes to data/derived/msr_v2 and results/msr_v2. Other macro inputs come from
the supplied results/numbers.json. Label comparisons use labels/v2_labels.csv.
The wider pipeline in src/run_all.sh uses the original eligibility rules.

* RQ1 and Table I use s00, s06, s07 and msr_v2_age. Figure 1 is an excerpt from the example in results.
* RQ2 uses s06, s13 and s14. Figure 2 uses msr_review_figure.py for pointwise
  repository bootstrap intervals. The plot written by s14 uses individual files.
* RQ3 and Table II use msr_v2_checks.py, which also runs msr_review_checks.py
  (message and UTC activity sensitivity, implementation extent) and
  msr_v2_round2_checks.py (reference group, repository rates and matched creation commits).
  The clustering check holds repository membership fixed across 100 draws.
  The random-label expectation conditions on eligible files separately in each draw.

The bootstrap seed for group comparisons and timing bands is 20261222.
