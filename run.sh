#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT=8080
DATA_DIR="./data"

if [[ -t 1 && -z "${NO_COLOR:-}" ]]; then
  BOLD=$'\033[1m'
  DIM=$'\033[2m'
  GREEN=$'\033[32m'
  CYAN=$'\033[36m'
  RED=$'\033[31m'
  YELLOW=$'\033[33m'
  RESET=$'\033[0m'
else
  BOLD=""
  DIM=""
  GREEN=""
  CYAN=""
  RED=""
  YELLOW=""
  RESET=""
fi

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
[[ -n "${OCR_MODEL_DIR:-}" ]] || export OCR_MODEL_DIR="$DATA_DIR/models"

RUN_DIR="$ROOT/.run"
mkdir -p "$RUN_DIR"
PID_FILE="$RUN_DIR/server.pid"
LOG_FILE="$RUN_DIR/server.out"

if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "${YELLOW}服务已在运行${RESET}，pid $(cat "$PID_FILE")" >&2
  exit 1
fi

nohup "$PYTHON_BIN" -m backend serve \
  --host 127.0.0.1 \
  --port "$PORT" \
  --data-dir "$DATA_DIR" \
  > "$LOG_FILE" 2>&1 &
PID=$!
echo "$PID" > "$PID_FILE"

ready=0
for _ in $(seq 1 40); do
  kill -0 "$PID" 2>/dev/null || break
  if curl -fsS --max-time 1 "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1; then
    ready=1
    break
  fi
  sleep 0.5
done

if [[ "$ready" != "1" ]]; then
  echo "${RED}服务启动失败${RESET}，最近输出：" >&2
  tail -n 20 "$LOG_FILE" >&2
  kill "$PID" 2>/dev/null || true
  rm -f "$PID_FILE"
  exit 1
fi

echo "${GREEN}${BOLD}服务已启动${RESET}"
printf '  %s服务地址%s    %shttp://127.0.0.1:%s%s\n' "$DIM" "$RESET" "$CYAN" "$PORT" "$RESET"
printf '  %s数据目录%s    %s%s%s\n' "$DIM" "$RESET" "$CYAN" "$DATA_DIR" "$RESET"
printf '  %s模型目录%s    %s%s%s\n' "$DIM" "$RESET" "$CYAN" "$OCR_MODEL_DIR" "$RESET"
printf '  %s进程 PID%s    %s\n' "$DIM" "$RESET" "$PID"
printf '  %s启动日志%s    %s%s%s\n' "$DIM" "$RESET" "$CYAN" "$LOG_FILE" "$RESET"
