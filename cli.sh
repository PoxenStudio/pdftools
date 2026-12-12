#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

if [[ -n "${PYTHON:-}" ]]; then
  PYTHON_BIN="$PYTHON"
elif [[ -x "$ROOT/.venv/bin/python" ]]; then
  PYTHON_BIN="$ROOT/.venv/bin/python"
else
  PYTHON_BIN="python3"
fi

if [[ -z "${PADDLEOCR_VENV:-}" && -x "$ROOT/.venvs/paddleocr/bin/python" ]]; then
  export PADDLEOCR_VENV="$ROOT/.venvs/paddleocr"
fi
[[ -n "${OCR_MODEL_DIR:-}" ]] || export OCR_MODEL_DIR="$ROOT/data/models"

exec "$PYTHON_BIN" -m backend "$@"
