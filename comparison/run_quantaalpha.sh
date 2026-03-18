#!/usr/bin/env bash
# =============================================================================
# Run QuantaAlpha factor mining with evolution
# Usage: ./run_quantaalpha.sh "direction" run_name [max_rounds]
# Logs to: comparison/logs/{run_name}_quantaalpha.log
# =============================================================================
set -euo pipefail

DIRECTION="${1:?Usage: $0 \"direction\" run_name [max_rounds]}"
RUN_NAME="${2:?Usage: $0 \"direction\" run_name [max_rounds]}"
MAX_ROUNDS="${3:-5}"

AA_ROOT="/Users/hanguyen/AlphaAgent"
QA_ROOT="${AA_ROOT}/QuantaAlpha-main"
LOG_DIR="${AA_ROOT}/comparison/logs"
LOG_FILE="${LOG_DIR}/${RUN_NAME}_quantaalpha.log"
CONFIG="${QA_ROOT}/configs/experiment_vn.yaml"
mkdir -p "${LOG_DIR}"

echo "============================================================"
echo "QuantaAlpha: direction='${DIRECTION}'"
echo "  max_rounds=${MAX_ROUNDS}"
echo "  config=${CONFIG}"
echo "  log=${LOG_FILE}"
echo "============================================================"

cd "${QA_ROOT}"
source "${QA_ROOT}/.env"
export OPENAI_API_KEY CHAT_MODEL REASONING_MODEL USE_LOCAL CONDA_ENV_NAME
export FACTOR_MINING_TIMEOUT FACTOR_CoSTEER_python_bin
export QLIB_DATA_DIR QLIB_PROVIDER_URI DATA_RESULTS_DIR

exec python -m quantaalpha.pipeline.factor_mining \
    --direction "${DIRECTION}" \
    --config_path "${CONFIG}" \
    2>&1 | tee "${LOG_FILE}"
