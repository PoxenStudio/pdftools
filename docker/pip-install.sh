#!/bin/sh
set -eu

pip_bin=$1
shift

if [ -f /wheels/.wheels-complete ]; then
  exec "$pip_bin" install --no-cache-dir --no-index --find-links=/wheels "$@"
fi

exec "$pip_bin" install --no-cache-dir --find-links=/wheels "$@"
