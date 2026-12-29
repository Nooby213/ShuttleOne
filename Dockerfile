# The owner's private site: web and API in one container. See docs/adr/017-private-hosting.md.
FROM node:24-trixie-slim AS web
WORKDIR /src
RUN npm install --global pnpm@10.28.0
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN NEXT_OUTPUT=standalone pnpm build

FROM python:3.13-slim-trixie
COPY --from=web /usr/local/bin/node /usr/local/bin/node
ENV PATH=/app/backend/.venv/bin:$PATH \
  PYTHONDONTWRITEBYTECODE=1 \
  SHUTTLEONE_ENVIRONMENT=private \
  SHUTTLEONE_DATA_MODE=live \
  SHUTTLEONE_LOCAL_ADMIN=true

WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN pip install --no-cache-dir uv==0.11.32 \
  && UV_PYTHON_DOWNLOADS=never uv sync --locked --no-dev --no-cache --compile-bytecode \
  && pip uninstall --yes uv
COPY backend/alembic.ini ./
COPY backend/migrations ./migrations
COPY backend/app ./app
RUN python -m compileall -q app migrations
COPY fixtures /app/fixtures
COPY --from=web /src/.next/standalone /app/web
COPY --from=web /src/.next/static /app/web/.next/static
COPY deploy/start.sh /app/start.sh

USER nobody
EXPOSE 3000
CMD ["/app/start.sh"]
