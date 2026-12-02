# Browser image of `make screenshots` (docker-compose.yml, profile tools): Linux Chromium renders the same
# pixels on every machine. `make e2e` runs the same locked suite on the host. Same Python as the services.
FROM python:3.15-slim
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/uv
WORKDIR /repo/e2e
ENV UV_PROJECT_ENVIRONMENT=/venv PATH="/venv/bin:$PATH" PYTHONUNBUFFERED=1 PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
COPY pyproject.toml uv.lock ./
# socat: the browser must reach S3 at the public endpoint signed in photo URLs (localhost:8333).
# curl: scripts/fake-camera.sh. libatomic1: the Node driver bundled with Playwright.
RUN uv sync --locked --no-install-project \
 && apt-get update \
 && apt-get install -y --no-install-recommends curl socat libatomic1 \
 && playwright install --with-deps chromium \
 && rm -rf /var/lib/apt/lists/*
