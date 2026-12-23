#!/usr/bin/env bash
# Rebuild the MSR calendar-day analyses after fetching the raw tables.
# Reuse the existing non-age analyses in results/numbers.json (course pipeline).
set -euo pipefail
cd "$(dirname "$0")/.."
export SPECMINE_MSR_V2=1
for step in s00_headline s06_revision_split s07_bootstrap s13_living_features s14_rq2_maintenance msr_v2_age; do
    "${PY:-python}" "src/$step.py"
done
