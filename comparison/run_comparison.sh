#!/usr/bin/env bash
# =============================================================================
# Master: run AlphaAgent and QuantaAlpha in parallel on the same direction
# Usage: ./run_comparison.sh "direction" comp_name [aa_loops] [qa_max_rounds]
# =============================================================================
set -euo pipefail

DIRECTION="${1:?Usage: $0 \"direction\" comp_name [aa_loops] [qa_max_rounds]}"
COMP_NAME="${2:?Usage: $0 \"direction\" comp_name [aa_loops] [qa_max_rounds]}"
AA_LOOPS="${3:-10}"
QA_MAX_ROUNDS="${4:-5}"

AA_ROOT="/Users/hanguyen/AlphaAgent"
COMP_DIR="${AA_ROOT}/comparison"
LOG_DIR="${COMP_DIR}/logs"
mkdir -p "${LOG_DIR}"

echo "============================================================"
echo "Comparison: ${COMP_NAME}"
echo "  Direction: ${DIRECTION}"
echo "  AlphaAgent: ${AA_LOOPS} loops (${AA_LOOPS}x5 = $((AA_LOOPS*5)) steps)"
echo "  QuantaAlpha: max_rounds=${QA_MAX_ROUNDS}"
echo "============================================================"
echo ""

# Launch AlphaAgent in background
echo "Starting AlphaAgent..."
bash "${COMP_DIR}/run_alphaagent.sh" "${DIRECTION}" "${COMP_NAME}" "${AA_LOOPS}" &
AA_PID=$!
echo "  PID: ${AA_PID}"
echo ""

# Launch QuantaAlpha in background
echo "Starting QuantaAlpha..."
bash "${COMP_DIR}/run_quantaalpha.sh" "${DIRECTION}" "${COMP_NAME}" "${QA_MAX_ROUNDS}" &
QA_PID=$!
echo "  PID: ${QA_PID}"
echo ""

echo "============================================================"
echo "Both systems running in background."
echo ""
echo "Monitor:"
echo "  tail -f ${LOG_DIR}/${COMP_NAME}_alphaagent.log"
echo "  tail -f ${LOG_DIR}/${COMP_NAME}_quantaalpha.log"
echo ""
echo "Extract results when done:"
echo "  python ${COMP_DIR}/extract_results.py \\"
echo "    ${LOG_DIR}/${COMP_NAME}_alphaagent.log \\"
echo "    ${LOG_DIR}/${COMP_NAME}_quantaalpha.log \\"
echo "    --name ${COMP_NAME}"
echo ""
echo "Kill:"
echo "  kill ${AA_PID} ${QA_PID}"
echo "============================================================"

# Wait for both
wait ${AA_PID} 2>/dev/null && echo "AlphaAgent finished." || echo "AlphaAgent exited with code $?."
wait ${QA_PID} 2>/dev/null && echo "QuantaAlpha finished." || echo "QuantaAlpha exited with code $?."

echo ""
echo "Both done. Run extract_results.py to compare."
