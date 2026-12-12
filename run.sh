#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT=8080
DATA_DIR="./data"

usage() {
  cat <<'EOF'
用法: ./run.sh [选项]

  -p, --port PORT        服务端口，默认 8080
  -d, --data-dir DIR     工作目录，默认 ./data
  -h, --help             显示帮助
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -p|--port)
      PORT="${2:?缺少端口参数}"
      shift 2
      ;;
    -d|--data-dir)
      DATA_DIR="${2:?缺少目录参数}"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "未知参数: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if ! [[ "$PORT" =~ ^[0-9]+$ ]] || ((PORT < 1 || PORT > 65535)); then
  echo "端口无效: $PORT" >&2
  exit 2
fi

cd "$ROOT"
[[ "$DATA_DIR" = /* ]] || DATA_DIR="$ROOT/${DATA_DIR#./}"
mkdir -p "$DATA_DIR"

if [[ -n "${PYTHON:-}" ]]; then
  PYTHON_BIN="$PYTHON"
elif [[ -x "$ROOT/.venv/bin/python" ]]; then
  PYTHON_BIN="$ROOT/.venv/bin/python"
else
  PYTHON_BIN="python3"
fi

if ! "$PYTHON_BIN" -c "import backend" >/dev/null 2>&1; then
  echo "无法导入 backend，请先安装依赖：pip install -e \".[dev]\"" >&2
  exit 1
fi

if [[ -z "${PADDLEOCR_VENV:-}" && -x "$ROOT/.venvs/paddleocr/bin/python" ]]; then
  export PADDLEOCR_VENV="$ROOT/.venvs/paddleocr"
fi
[[ -n "${OCR_MODEL_DIR:-}" ]] || export OCR_MODEL_DIR="$DATA_DIR/models"

RUN_DIR="$ROOT/.run"
mkdir -p "$RUN_DIR"
PID_FILE="$RUN_DIR/server.pid"
LOG_FILE="$RUN_DIR/server.out"

if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "服务已在运行，pid $(cat "$PID_FILE")" >&2
  exit 1
fi

nohup "$PYTHON_BIN" -m backend serve \
  --host 127.0.0.1 \
  --port "$PORT" \
  --data-dir "$DATA_DIR" \
  > "$LOG_FILE" 2>&1 &
echo $! > "$PID_FILE"

echo "服务已启动: http://127.0.0.1:$PORT"
echo "pid $(cat "$PID_FILE")，数据目录 $DATA_DIR，启动日志 $LOG_FILE"
