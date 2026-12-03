FROM node:26-alpine AS deps
WORKDIR /app
# renovate: datasource=npm depName=corepack
ARG COREPACK_VERSION=0.36.0
RUN npm install -g corepack@${COREPACK_VERSION} && corepack enable
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

# Sources and dev dependencies: what `make lint` and `make test-web` run in (docker-compose.yml, profile tools).
FROM deps AS tools
COPY . .

FROM deps AS build
COPY . .
ARG WEB_API_URL=http://api:5000
ENV WEB_API_URL=$WEB_API_URL NEXT_TELEMETRY_DISABLED=1
# public/ may be empty, and git does not track empty dirs: make sure it exists for the runtime stage.
RUN mkdir -p public && pnpm build

FROM node:26-alpine
WORKDIR /app
ENV NODE_ENV=production PORT=3000 HOSTNAME=0.0.0.0 NEXT_TELEMETRY_DISABLED=1
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
COPY --from=build /app/public ./public
# Release version reported on the admin system page (set by CI: X.Y.Z or the short sha). Last, so it never busts the cache.
ARG APP_VERSION=dev
ENV APP_VERSION=$APP_VERSION
USER node
EXPOSE 3000
CMD ["node", "server.js"]
