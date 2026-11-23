#!/usr/bin/env bash
# Hourly cron job: label the test split with an API model on the free tier, a few items at a time.
# Each call resumes the latest run for (split, model); it starts a new run only if none exists.
# The free tier gives roughly 15-20 requests a day and is often overloaded (503), so s11 stops on the daily
# quota or after its back-off, and the next hour's call picks up from there. flock prevents overlapping calls.
# Stops doing anything once every item of the run is ok.
#
# Install:  (crontab -l 2>/dev/null; echo "17 * * * * /mnt/data/Fall26/DevOps/FinalProject/src/llm_api_cron.sh") | crontab -
# Remove:   crontab -l | grep -v llm_api_cron.sh | crontab -
# Log:      labels/llm/logs/api_cron.log
set -u
SPLIT="${SPLIT:-test}"
MODEL="${MODEL:-gemini-4-hydrogen}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PY:-$HOME/.venvs/specmine-living/bin/python}"
LOG="$ROOT/labels/llm/logs/api_cron.log"
mkdir -p "$(dirname "$LOG")"

exec 9>"/tmp/llm_api_cron_${SPLIT}_${MODEL}.lock"
flock -n 9 || exit 0

cd "$ROOT/src" || exit 1
RUN="$(ls -d "$ROOT"/labels/llm/runs/"${SPLIT}"_v1_gemini_"${MODEL}"_* 2>/dev/null | sort | tail -1)"
{
  echo "=== $(date -Is) split=$SPLIT model=$MODEL run=${RUN:+$(basename "$RUN")}"
  if [ -n "$RUN" ] && [ -f "$RUN/labels.csv" ]; then
    total=$("$PY" -c "import json,sys;print(json.load(open(sys.argv[1]))['n_items'])" "$RUN/manifest.json")
    ok=$(grep -c ',ok,' "$RUN/labels.csv" || true)
    if [ "$ok" -ge "$total" ]; then echo "complete ($ok/$total); nothing to do"; exit 0; fi
  fi
  if [ -n "$RUN" ]; then
    "$PY" s11_llm_label.py run --resume "$(basename "$RUN")"
  else
    "$PY" s11_llm_label.py run --split "$SPLIT" --model "$MODEL" --rpm 5
  fi
  echo "exit $?"
} >>"$LOG" 2>&1
