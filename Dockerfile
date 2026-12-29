# The public demo: synthetic data only, everything in one container. See docs/adr/017-demo-hosting.md.
FROM node:24-trixie-slim AS web
WORKDIR /src
RUN npm install --global pnpm@10.28.0
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN NEXT_OUTPUT=standalone pnpm build

FROM postgres:18.7-trixie
# All three official images are built on the same Debian release, so the programs can be copied.
COPY --from=python:3.13-slim-trixie /usr/local /usr/local
RUN ldconfig
COPY --from=web /usr/local/bin/node /usr/local/bin/node

ENV PATH=/app/backend/.venv/bin:$PATH \
  PYTHONDONTWRITEBYTECODE=1 \
  PGDATA=/app/db \
  SHUTTLEONE_ENVIRONMENT=staging \
  SHUTTLEONE_DATA_MODE=demo \
  SHUTTLEONE_DATABASE_URL=postgresql+psycopg://postgres@localhost:5432/shuttleone

WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN pip install --no-cache-dir uv==0.11.32 \
  && UV_PYTHON_DOWNLOADS=never uv sync --locked --no-dev --no-cache --compile-bytecode \
  && pip uninstall --yes uv
COPY backend/alembic.ini ./
COPY backend/migrations ./migrations
COPY backend/app ./app
RUN python -m compileall -q app
COPY fixtures /app/fixtures
COPY --from=web /src/.next/standalone /app/web
COPY --from=web /src/.next/static /app/web/.next/static
COPY deploy/start.sh /app/start.sh
RUN install -d -o postgres -g postgres /app/db && install -o postgres /dev/null /app/demo-date

USER postgres
# No password: the database listens inside the container only and holds nothing but demo data,
# which every start creates again. That is also why it may skip waiting for the disk.
RUN set -eu; PGBIN=$(echo /usr/lib/postgresql/*/bin); \
  "$PGBIN/initdb" -D "$PGDATA" --auth=trust --encoding=UTF8 --locale=C.UTF-8 >/dev/null; \
  printf '%s\n' "listen_addresses = 'localhost'" "unix_socket_directories = '/tmp'" \
    "shared_buffers = 32MB" "max_connections = 30" "fsync = off" >> "$PGDATA/postgresql.conf"; \
  "$PGBIN/pg_ctl" -D "$PGDATA" -w start >/dev/null; \
  "$PGBIN/createdb" -h localhost shuttleone; \
  TZ=Asia/Seoul date +%F > /app/demo-date; \
  alembic upgrade head; python -m app.seed; python -m app.demo.load; python -m app.collectors; \
  "$PGBIN/pg_ctl" -D "$PGDATA" -w -m fast stop >/dev/null

EXPOSE 3000
STOPSIGNAL SIGTERM
ENTRYPOINT []
CMD ["/app/start.sh"]
