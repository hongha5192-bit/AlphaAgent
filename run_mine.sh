#!/bin/bash
# Usage: bash run_mine.sh ["direction"] [step_n]
# No step_n = run infinite (until Ctrl+C)
cd /Users/hanguyen/AlphaAgent
set -a
source .env
set +a
export PATH=/opt/anaconda3/envs/alphaagent/bin:$PATH

DIRECTION="${1:-}"
STEP_N="${2:-}"

CMD="/opt/anaconda3/envs/alphaagent/bin/python alphaagent/app/qlib_rd_loop/factor_mining.py"

if [ -n "$DIRECTION" ]; then
  CMD="$CMD --direction \"$DIRECTION\""
fi

if [ -n "$STEP_N" ]; then
  CMD="$CMD --step_n $STEP_N"
fi

exec bash -c "$CMD"
