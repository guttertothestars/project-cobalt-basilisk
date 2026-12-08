#!/usr/bin/env bash
# One-shot job for after the Gemini reset (2026-12-01): (1) record the roswell-7 demo take with Stage 2 v2, so the
# matrix shows the risk marker; (2) Stage 2 v2 run 2 on all 6 RFPs. Demo first: it matters most for Dec 8.
# Up to 3 attempts each, 20 min apart, to ride out Gemini "high demand" errors.
# Log: eval/results/morning-v2-<date>.log
set -u
cd "$(dirname "$0")/.."
LOG="eval/results/morning-v2-$(date +%F).log"
PY=.venv/bin/python
TAKE=eval/replays/roswell-7-v2.json
V2KEY=$(grep '^DIFY_STAGE2_V2_KEY=' .env | cut -d= -f2-)
v2_missing() {
  $PY - <<'PYEOF'
import json, glob
n = 0
for rfp in sorted(glob.glob("eval/rfps/*.pdf")):
    stem = rfp.split("/")[-1][:-4]
    try:
        n += "error" in json.load(open(f"eval/results/runs/final-stage2-v2/{stem}__run2.json"))
    except FileNotFoundError:
        n += 1
print(n)
PYEOF
}
{
  echo "=== start $(date)"
  [ -n "$V2KEY" ] || { echo "DIFY_STAGE2_V2_KEY missing from .env"; exit 1; }
  for attempt in 1 2 3; do
    [ -f "$TAKE" ] && break
    echo "--- demo take, attempt $attempt"
    TMP="eval/replays/.roswell-7-v2-attempt$attempt.json"
    rm -f "$TMP"
    if DIFY_STAGE2_KEY="$V2KEY" $PY scripts/record_demo.py --rfp eval/fixtures/roswell-7.txt --out "$TMP" \
         --stages 2 3 4 6; then
      mv "$TMP" "$TAKE"; echo "demo take saved: $TAKE"
    else
      echo "demo take failed (partial log kept at $TMP)"
      [ "$attempt" -lt 3 ] && sleep 1200
    fi
  done
  for pass in 1 2 3; do
    left=$(v2_missing); echo "--- v2 run 2, pass $pass: $left of 6 still to do"
    [ "$left" -eq 0 ] && break
    $PY scripts/run_eval.py run --app stage2-v2 --all --runs 2 --config final-stage2-v2 --sleep 60 2>&1 | grep -v '^skip'
    [ "$(v2_missing)" -eq 0 ] && break
    [ "$pass" -lt 3 ] && sleep 1200
  done
  $PY scripts/run_eval.py score > /dev/null 2>&1
  echo "=== end $(date): demo take $([ -f "$TAKE" ] && echo saved || echo MISSING); v2 run 2: $(v2_missing) of 6 still to do"
} >> "$LOG" 2>&1
