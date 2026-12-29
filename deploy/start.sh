#!/bin/bash
# Runs the owner's private site in one container: API and web. Only the web port can be reached
# from outside. If one of them ends, the container ends, so the host restarts it.
set -euo pipefail
trap 'exit 0' TERM

password=${SHUTTLEONE_PASSWORD:-}
if [ ${#password} -lt 12 ]; then
  echo "SHUTTLEONE_PASSWORD needs at least 12 characters. The site does not start without a login." >&2
  exit 1
fi

cd /app/backend
alembic upgrade head
python -m app.seed
uvicorn --factory app.main:create_app --host 127.0.0.1 --port 8000 --no-access-log &

cd /app/web
HOSTNAME=0.0.0.0 PORT=${PORT:-3000} API_BASE_URL=http://127.0.0.1:8000 \
  API_TIMEOUT_MS=15000 node server.js &

wait -n
exit 1
