#!/bin/bash
# Start AlphaAgentEvo fine-tuned Qwen3-4B as OpenAI-compatible API on port 8100.
# Run this before run_mine_local.sh
#
# Usage: bash start_model.sh

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

MODEL_PATH="${MODEL_PATH:-$SCRIPT_DIR}"
PORT="${PORT:-8100}"

export PATH=/home/dc_analyst/anaconda3/envs/alphaevo/bin:$PATH

echo "============================================"
echo "  AlphaAgentEvo Model Server"
echo "  Model: $MODEL_PATH"
echo "  URL:   http://localhost:$PORT/v1"
echo "============================================"

exec /home/dc_analyst/anaconda3/envs/alphaevo/bin/python \
    "$SCRIPT_DIR/AAE-VN/serve_model.py" \
    --model "$MODEL_PATH" \
    --port "$PORT"
