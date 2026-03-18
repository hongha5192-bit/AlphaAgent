#!/usr/bin/env bash
# =============================================================================
# One-time setup for AlphaAgent vs QuantaAlpha comparison
# Run from: cd ~/AlphaAgent && bash comparison/setup.sh
# =============================================================================
set -euo pipefail

AA_ROOT="/Users/hanguyen/AlphaAgent"
QA_ROOT="${AA_ROOT}/QuantaAlpha-main"

echo "============================================================"
echo "AlphaAgent vs QuantaAlpha — Setup"
echo "============================================================"

# ── Step 1: Install QuantaAlpha ──────────────────────────────────────────────
echo ""
echo "[1/5] Installing QuantaAlpha (editable mode)..."
if python -c "import quantaalpha" 2>/dev/null; then
    echo "  quantaalpha already installed, skipping pip install"
else
    pip install -e "${QA_ROOT}"
    echo "  Done."
fi

# ── Step 2: Create QuantaAlpha .env ──────────────────────────────────────────
echo ""
echo "[2/5] Creating QuantaAlpha .env..."
AA_ENV="${AA_ROOT}/.env"
QA_ENV="${QA_ROOT}/.env"

if [ ! -f "${AA_ENV}" ]; then
    echo "  ERROR: AlphaAgent .env not found at ${AA_ENV}"
    exit 1
fi

# Extract API key from AlphaAgent .env
OPENAI_KEY=$(grep '^OPENAI_API_KEY=' "${AA_ENV}" | cut -d'=' -f2-)
CHAT_MODEL=$(grep '^CHAT_MODEL=' "${AA_ENV}" | cut -d'=' -f2- || echo "o3-mini")
REASONING_MODEL=$(grep '^REASONING_MODEL=' "${AA_ENV}" | cut -d'=' -f2- || echo "o3-mini")

cat > "${QA_ENV}" << ENVEOF
QLIB_DATA_DIR=~/.qlib/qlib_data/vn_data
QLIB_PROVIDER_URI=~/.qlib/qlib_data/vn_data
DATA_RESULTS_DIR=results/
OPENAI_API_KEY=${OPENAI_KEY}
CHAT_MODEL=${CHAT_MODEL}
REASONING_MODEL=${REASONING_MODEL}
USE_LOCAL=True
CONDA_ENV_NAME=alphaagent
FACTOR_MINING_TIMEOUT=999999
FACTOR_CoSTEER_python_bin=/opt/anaconda3/envs/alphaagent/bin/python
ENVEOF
echo "  Created ${QA_ENV}"

# ── Step 3: Symlink data ────────────────────────────────────────────────────
echo ""
echo "[3/5] Symlinking data..."
QA_DATA="${QA_ROOT}/git_ignore_folder/factor_implementation_source_data"
AA_DATA="${AA_ROOT}/git_ignore_folder/factor_implementation_source_data"

mkdir -p "${QA_DATA}"

H5_FILE="daily_pv.h5"
if [ -L "${QA_DATA}/${H5_FILE}" ]; then
    echo "  Symlink already exists: ${QA_DATA}/${H5_FILE}"
elif [ -f "${QA_DATA}/${H5_FILE}" ]; then
    echo "  File already exists (not symlink): ${QA_DATA}/${H5_FILE}"
else
    if [ -f "${AA_DATA}/${H5_FILE}" ]; then
        ln -s "${AA_DATA}/${H5_FILE}" "${QA_DATA}/${H5_FILE}"
        echo "  Symlinked ${H5_FILE}"
    else
        echo "  WARNING: Source h5 not found at ${AA_DATA}/${H5_FILE}"
    fi
fi

# ── Step 4: Create comparison directories ────────────────────────────────────
echo ""
echo "[4/5] Creating comparison directories..."
mkdir -p "${AA_ROOT}/comparison/logs"
mkdir -p "${AA_ROOT}/comparison/results"
echo "  Done."

# ── Step 5: Verify ──────────────────────────────────────────────────────────
echo ""
echo "[5/5] Verification..."

PASS=true

# Check quantaalpha importable
if python -c "import quantaalpha; print('  quantaalpha: OK')" 2>/dev/null; then
    :
else
    echo "  quantaalpha: FAIL — not importable"
    PASS=false
fi

# Check h5 symlink
if [ -e "${QA_DATA}/${H5_FILE}" ]; then
    echo "  h5 data: OK (${QA_DATA}/${H5_FILE})"
else
    echo "  h5 data: FAIL — not found"
    PASS=false
fi

# Check qlib data dir
QLIB_VN="$HOME/.qlib/qlib_data/vn_data"
if [ -d "${QLIB_VN}" ]; then
    echo "  qlib vn_data: OK (${QLIB_VN})"
else
    echo "  qlib vn_data: FAIL — directory not found"
    PASS=false
fi

# Check .env
if [ -f "${QA_ENV}" ]; then
    echo "  QuantaAlpha .env: OK"
else
    echo "  QuantaAlpha .env: FAIL"
    PASS=false
fi

# Check VN configs
if [ -f "${QA_ROOT}/quantaalpha/factors/factor_template/conf_baseline.yaml" ]; then
    echo "  conf_baseline.yaml: OK"
else
    echo "  conf_baseline.yaml: FAIL"
    PASS=false
fi

if [ -f "${QA_ROOT}/configs/experiment_vn.yaml" ]; then
    echo "  experiment_vn.yaml: OK"
else
    echo "  experiment_vn.yaml: FAIL"
    PASS=false
fi

echo ""
if $PASS; then
    echo "============================================================"
    echo "Setup complete. Ready to run comparisons."
    echo "============================================================"
else
    echo "============================================================"
    echo "Setup had warnings. Check messages above."
    echo "============================================================"
    exit 1
fi
