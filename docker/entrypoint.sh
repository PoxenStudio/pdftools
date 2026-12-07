#!/bin/sh
set -eu

mkdir -p /data/out /data/in /models 2>/dev/null || true

if [ -d /opt/models ]; then
  for entry in /opt/models/*; do
    [ -e "$entry" ] || continue
    name=$(basename "$entry")
    if [ ! -e "/models/$name" ]; then
      ln -s "$entry" "/models/$name" 2>/dev/null || true
    fi
  done
fi

exec "$@"
