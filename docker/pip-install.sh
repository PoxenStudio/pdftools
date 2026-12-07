#!/bin/sh
set -eu

pip_bin=$1
shift

if [ -d /wheels ] && find /wheels -maxdepth 1 -name '*.whl' -print -quit | grep -q .; then
  exec "$pip_bin" install --no-cache-dir --no-index --find-links=/wheels "$@"
fi

exec "$pip_bin" install --no-cache-dir --find-links=/wheels "$@"
