#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="$ROOT/.run/server.pid"

if [[ -t 1 && -z "${NO_COLOR:-}" ]]; then
  BOLD=$'\033[1m'
  DIM=$'\033[2m'
  GREEN=$'\033[32m'
  RESET=$'\033[0m'
else
  BOLD=""
  DIM=""
  GREEN=""
  RESET=""
fi

if [[ ! -f "$PID_FILE" ]]; then
  echo "${DIM}服务未运行${RESET}"
  exit 0
fi

PID="$(cat "$PID_FILE")"
if ! kill -0 "$PID" 2>/dev/null; then
  rm -f "$PID_FILE"
  echo "${DIM}服务未运行${RESET}"
  exit 0
fi

kill "$PID"
for _ in $(seq 1 20); do
  kill -0 "$PID" 2>/dev/null || break
  sleep 0.5
done
if kill -0 "$PID" 2>/dev/null; then
  kill -9 "$PID"
fi
rm -f "$PID_FILE"
echo "${GREEN}${BOLD}服务已停止${RESET} ${DIM}pid $PID${RESET}"
