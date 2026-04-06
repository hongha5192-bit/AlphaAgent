#!/bin/bash
# Run AlphaAgent factor mining using local fine-tuned Qwen3-4B instead of ChatGPT.
# Requires: model server running on port 8100 (start with start_model.sh)
#           backtest API running on port 8002 (start with AAE-VN/start_api.sh)
#
# Usage: bash run_mine_local.sh ["direction"] [step_n]

set -euo pipefail
cd /home/dc_analyst/Ha/AlphaAgent

set -a
source .env.local
set +a

export PATH=/home/dc_analyst/anaconda3/envs/alphaevo/bin:$PATH

DIRECTION="${1:-}"
STEP_N="${2:-}"

CMD="/home/dc_analyst/anaconda3/envs/alphaevo/bin/python alphaagent/app/qlib_rd_loop/factor_mining.py"

if [ -n "$DIRECTION" ]; then
  CMD="$CMD --direction \"$DIRECTION\""
fi

if [ -n "$STEP_N" ]; then
  CMD="$CMD --step_n $STEP_N"
fi

echo "============================================"
echo "  AlphaAgent with local Qwen3-4B model"
echo "  Model API: http://localhost:8100/v1"
echo "  Backtest:  http://localhost:8002"
echo "============================================"
exec bash -c "$CMD"
