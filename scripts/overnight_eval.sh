#!/usr/bin/env bash
# Unattended Gemini-half final eval (baseline + Stage 2, all 6 RFPs, runs 1-2). Meant for a timer after the
# Gemini daily reset (midnight Pacific). Saved runs are skipped; failed ones are retried. Up to 3 passes,
# 20 min apart, to ride out Gemini "high demand" errors; stops early once all 24 runs are saved.
# Log: eval/results/overnight-<date>.log
set -u
cd "$(dirname "$0")/.."
LOG="eval/results/overnight-$(date +%F).log"
PY=.venv/bin/python
missing() {
  $PY - <<'PYEOF'
import json, glob
n = 0
for cfg in ("final-stage2", "final-baseline"):
    for rfp in sorted(glob.glob("eval/rfps/*.pdf")):
        stem = rfp.split("/")[-1][:-4]
        for k in (1, 2):
            try:
                ok = "error" not in json.load(open(f"eval/results/runs/{cfg}/{stem}__run{k}.json"))
            except FileNotFoundError:
                ok = False
            n += not ok
print(n)
PYEOF
}
{
  echo "=== start $(date)"
  for pass in 1 2 3; do
    left=$(missing); echo "--- pass $pass: $left of 24 runs still to do"
    [ "$left" -eq 0 ] && break
    $PY scripts/run_eval.py run --app stage2   --all --runs 2 --config final-stage2   --sleep 60 2>&1 | grep -v '^skip'
    $PY scripts/run_eval.py run --app baseline --all --runs 2 --config final-baseline --sleep 60 2>&1 | grep -v '^skip'
    [ "$(missing)" -eq 0 ] && break
    [ "$pass" -lt 3 ] && sleep 1200
  done
  echo "=== end $(date): $(missing) of 24 runs still to do"
} >> "$LOG" 2>&1
