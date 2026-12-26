#!/usr/bin/env bash
set -euo pipefail

# Configuration
WORKDIR="${LABGRID_SETUP_DIR:-${HOME}/labgrid-setup}"
VENV_DIR="${WORKDIR}/.venv"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 is not installed" >&2
    exit 1
fi

mkdir -p "${WORKDIR}"

if [[ ! -d "${VENV_DIR}" ]]; then
    echo "[*] Creating virtual environment in ${VENV_DIR}..."
    python3 -m venv "${VENV_DIR}"
else
    echo "[*] Reusing existing virtual environment in ${VENV_DIR}..."
fi

source "${VENV_DIR}/bin/activate"

echo "[*] Upgrading pip and wheel..."
pip install --upgrade pip wheel

echo "[*] Installing Labgrid..."
pip install labgrid

echo "[*] Verifying installed Labgrid tools..."
command -v labgrid-coordinator
command -v labgrid-exporter
command -v labgrid-client

echo ""
echo "[*] Labgrid environment is ready."
echo "    Activate it with: source ${VENV_DIR}/bin/activate"
