#!/usr/bin/env bash
# =============================================================================
# Run AlphaAgent factor mining
# Usage: ./run_alphaagent.sh "direction" run_name [loops]
# Logs to: comparison/logs/{run_name}_alphaagent.log
# =============================================================================
set -euo pipefail

DIRECTION="${1:?Usage: $0 \"direction\" run_name [loops]}"
RUN_NAME="${2:?Usage: $0 \"direction\" run_name [loops]}"
LOOPS="${3:-10}"

AA_ROOT="/Users/hanguyen/AlphaAgent"
LOG_DIR="${AA_ROOT}/comparison/logs"
LOG_FILE="${LOG_DIR}/${RUN_NAME}_alphaagent.log"
mkdir -p "${LOG_DIR}"

STEP_N=$((LOOPS * 5))

echo "============================================================"
echo "AlphaAgent: direction='${DIRECTION}'"
echo "  loops=${LOOPS}, step_n=${STEP_N}"
echo "  log=${LOG_FILE}"
echo "============================================================"

cd "${AA_ROOT}"
source "${AA_ROOT}/.env"
export OPENAI_API_KEY CHAT_MODEL REASONING_MODEL USE_LOCAL FACTOR_CoSTEER_python_bin

exec python alphaagent/app/qlib_rd_loop/factor_mining.py \
    --direction "${DIRECTION}" \
    --step_n "${STEP_N}" \
    2>&1 | tee "${LOG_FILE}"
