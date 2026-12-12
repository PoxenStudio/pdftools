#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

pick_python() {
  local candidates=()
  [[ -n "${PYTHON:-}" ]] && candidates+=("$PYTHON")
  [[ -x "$ROOT/.venv/bin/python" ]] && candidates+=("$ROOT/.venv/bin/python")
  candidates+=("python3" "python")
  local candidate
  for candidate in "${candidates[@]}"; do
    if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c "import backend.cli" >/dev/null 2>&1; then
      printf '%s\n' "$candidate"
      return 0
    fi
  done
  return 1
}

if ! PYTHON_BIN="$(pick_python)"; then
  echo "未找到已安装项目依赖的 Python，请先 pip install -e \".[dev]\"，或用 PYTHON 指定解释器" >&2
  exit 1
fi

if [[ -z "${PADDLEOCR_VENV:-}" && -x "$ROOT/.venvs/paddleocr/bin/python" ]]; then
  export PADDLEOCR_VENV="$ROOT/.venvs/paddleocr"
fi
[[ -n "${OCR_MODEL_DIR:-}" ]] || export OCR_MODEL_DIR="$ROOT/data/models"

exec "$PYTHON_BIN" -m backend "$@"
