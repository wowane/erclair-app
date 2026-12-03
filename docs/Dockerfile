# The documentation site as a static image: MkDocs builds it (strict, as `mkdocs.yml` asks), nginx serves it.
# Build from the repository root, which holds mkdocs.yml: docker build -f docs/Dockerfile .
FROM python:3.15-slim AS build
WORKDIR /src
COPY docs/requirements.txt docs/requirements.txt
RUN pip install --no-cache-dir -r docs/requirements.txt
COPY mkdocs.yml ./
COPY docs docs
RUN mkdocs build

FROM nginxinc/nginx-unprivileged:1.31.7-alpine
COPY docs/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/site /usr/share/nginx/html
# Release version (set by CI: X.Y.Z or the short sha). Last, so it never busts the cache.
ARG APP_VERSION=dev
ENV APP_VERSION=$APP_VERSION
EXPOSE 8080
