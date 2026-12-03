FROM python:3.15-slim
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/uv
WORKDIR /app
ENV UV_PROJECT_ENVIRONMENT=/venv PATH="/venv/bin:$PATH" PYTHONPATH=/app/src PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock* ./
RUN uv sync --no-install-project --no-dev
COPY . .
# Release version reported on the admin system page (set by CI: X.Y.Z or the short sha). Last, so it never busts the cache.
ARG APP_VERSION=dev
ENV APP_VERSION=$APP_VERSION
EXPOSE 5000
# Production entrypoint; docker-compose overrides it with the dev server. The multiprocess dir is
# what makes Prometheus metrics span gunicorn's workers (see gunicorn.conf.py).
CMD ["sh", "-c", "alembic upgrade head && flask --app erclair_api seed && PROMETHEUS_MULTIPROC_DIR=/tmp/prometheus exec gunicorn -c gunicorn.conf.py 'erclair_api:create_app()'"]
