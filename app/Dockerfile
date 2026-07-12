# --- builder: resolve + install dependencies with Poetry into an in-project venv ---
FROM python:3.12-slim AS builder

ARG POETRY_VERSION=2.4.1
ENV POETRY_HOME=/opt/poetry \
    POETRY_NO_INTERACTION=1 \
    POETRY_VIRTUALENVS_IN_PROJECT=true
RUN pip install --no-cache-dir "poetry==${POETRY_VERSION}"
ENV PATH="${POETRY_HOME}/bin:${PATH}"

WORKDIR /app

# Only the lock files here — the dependency layer stays cached across source edits.
# --no-root skips installing this project itself: the runtime stage runs straight
# against the source tree below, it never needs `payments-api` importable as an
# installed package.
COPY pyproject.toml poetry.lock ./
RUN poetry install --only main --no-root

# --- runtime: just the venv + source, no Poetry/pip/build tools ---
FROM python:3.12-slim AS runtime
WORKDIR /app
ENV PATH="/app/.venv/bin:${PATH}"

COPY --from=builder /app/.venv ./.venv
COPY src ./src
COPY alembic ./alembic
COPY alembic.ini ./

COPY docker-entrypoint.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/docker-entrypoint.sh

EXPOSE 8000
ENTRYPOINT ["docker-entrypoint.sh"]
