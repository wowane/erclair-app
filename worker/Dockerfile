FROM python:3.15-slim
# exiftool: camera metadata and RAW embedded previews for every brand (see metadata.py).
RUN apt-get update \
 && apt-get install -y --no-install-recommends libimage-exiftool-perl \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/uv
WORKDIR /app
ENV UV_PROJECT_ENVIRONMENT=/venv PATH="/venv/bin:$PATH" PYTHONPATH=/app/src PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock* ./
RUN uv sync --no-install-project --no-dev
COPY . .

# Release version reported on the admin system page (set by CI: X.Y.Z or the short sha). Last, so it never busts the cache.
ARG APP_VERSION=dev
ENV APP_VERSION=$APP_VERSION
CMD ["python", "-m", "erclair_worker"]
