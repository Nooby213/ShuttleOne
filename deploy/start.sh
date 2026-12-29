#!/bin/bash
# Runs the public demo in one container: database, API and web. Only the web port is reachable
# from outside. If any of them ends, the container ends, so the host restarts it.
set -euo pipefail
trap 'exit 0' TERM

PGBIN=$(echo /usr/lib/postgresql/*/bin)
"$PGBIN/pg_ctl" -D "$PGDATA" -w -l /tmp/postgres.log start >/dev/null

cd /app/backend
uvicorn --factory app.main:create_app --host 127.0.0.1 --port 8000 --no-access-log &

# The image holds the demo data of the day it was built. Its dates are relative to today.
# `nice` lets a visitor's page go first on a small server.
(
  loaded=$(cat /app/demo-date)
  while true; do
    today=$(TZ=Asia/Seoul date +%F)
    if [ "$loaded" != "$today" ]; then
      if nice python -m app.demo.load && nice python -m app.collectors; then loaded=$today; fi
    fi
    sleep 600
  done
) &

cd /app/web
HOSTNAME=0.0.0.0 PORT=${PORT:-3000} API_BASE_URL=http://127.0.0.1:8000 \
  API_TIMEOUT_MS=15000 node server.js &

tail --pid="$(head -1 "$PGDATA/postmaster.pid")" -f /dev/null &

wait -n
exit 1
