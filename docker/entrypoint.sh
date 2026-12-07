#!/bin/sh
set -eu

mkdir -p /data/logs /data/models 2>/dev/null || true

if [ -d /opt/models ]; then
  for entry in /opt/models/*; do
    [ -e "$entry" ] || continue
    name=$(basename "$entry")
    if [ ! -e "/data/models/$name" ]; then
      ln -s "$entry" "/data/models/$name" 2>/dev/null || true
    fi
  done
fi

exec "$@"
