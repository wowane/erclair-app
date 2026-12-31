# Admin credentials, for `make screenshots`
-include api/.env

# Linters, from their official images
RUFF := docker run --rm --user $(shell id -u):$(shell id -g) -v "$$PWD:/src" -w /src ghcr.io/astral-sh/ruff:0.17.5
HADOLINT := docker run --rm -i -v "$$PWD/.hadolint.yaml:/.config/hadolint.yaml:ro" hadolint/hadolint:v2.14.0 hadolint
HELM_SH := docker run --rm --user $(shell id -u):$(shell id -g) -e HOME=/tmp -v "$$PWD:/src" -w /src --entrypoint sh alpine/helm:4.3.1 -ec

# Whole stack, apps included
COMPOSE := docker compose --profile full

# Apps on your machine. Their recipes are silent (@): the env files hold passwords.
ENV_FILES := api/.env worker/.env web/.env
UV_RUN := uv run --locked --env-file .env

# One-off checks in containers. Keep --no-deps: nerdctl would start a second Postgres on the dev volume and corrupt it.
TOOLS := docker compose --profile tools run --rm --no-deps

.DEFAULT_GOAL := help

help: ## Show this help
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

# --- Stack -------------------------------------------------------------------

# Created from the .env.example next to it, never overwritten
$(ENV_FILES):
	cp $@.example $@

setup: $(ENV_FILES) ## Prepare your machine: env files and dependencies (again after a lockfile change)
	@missing=; \
	for tool in uv node pnpm exiftool; do command -v $$tool >/dev/null || missing="$$missing $$tool"; done; \
	if [ -n "$$missing" ]; then echo "Missing:$$missing (see docs/getting-started/local-development.md)"; exit 1; fi
	@node -v | grep -q '^v$(shell cat .nvmrc)\.' || echo "Warning: Node $$(node -v), the project uses Node $(shell cat .nvmrc) (.nvmrc)"
	cd api && uv sync --locked
	cd worker && uv sync --locked
	cd e2e && uv sync --locked && uv run --locked python -m playwright install chromium
	cd web && pnpm install --frozen-lockfile

infra: ## Start the containers only (PostgreSQL, S3, FTP, Mailpit)
	@./scripts/infra-up.sh erclair-app

# Frees the ports held by `make docker`. By name: nerdctl's `compose rm <services>` removes the whole project.
dev: infra $(ENV_FILES) ## Containers and the three apps, in this terminal (http://localhost:3001)
	@docker rm -f erclair-app-api-1 erclair-app-worker-1 erclair-app-web-1 >/dev/null 2>&1 || true
	@MAKE='$(MAKE)' ./scripts/dev.sh

api: $(ENV_FILES) ## The API alone (http://localhost:5001)
	@cd api && $(UV_RUN) python -m alembic upgrade head \
	  && $(UV_RUN) python -m flask --app erclair_api seed \
	  && exec $(UV_RUN) python -m flask --app erclair_api run --port 5001 --debug

worker: $(ENV_FILES) ## The worker alone (needs exiftool)
	@cd worker && exec $(UV_RUN) python -m watchfiles --filter python "python -m erclair_worker" src

web: $(ENV_FILES) ## The web app alone (http://localhost:3001)
	@cd web && exec pnpm dev

docker: infra $(ENV_FILES) ## Whole stack in containers (http://localhost:3001)
	$(COMPOSE) up -d --build

down: ## Stop containers
	$(COMPOSE) down

reset: ## Stop and DELETE all local data (db, S3, FTP accounts and uploads)
	$(COMPOSE) down -v

camera: ## Send sample photos over FTP (FTP_USER=x FTP_PASSWORD=y)
	@test -n "$(FTP_USER)" -a -n "$(FTP_PASSWORD)" || { echo "Usage: make camera FTP_USER=<id> FTP_PASSWORD=<pwd>"; exit 1; }
	./scripts/fake-camera.sh "$(FTP_USER)" "$(FTP_PASSWORD)"

screenshots: $(ENV_FILES) ## Regenerate docs/screenshots on a demo stack (RESEED=1 to start over)
	@API_ADMIN_LOGIN='$(API_ADMIN_LOGIN)' API_ADMIN_PASSWORD='$(API_ADMIN_PASSWORD)' RESEED='$(RESEED)' ./scripts/screenshots.sh

docs: ## Serve the documentation with live reload (http://localhost:8000)
	docker run --rm -p 8000:8000 -v "$$PWD:/docs" squidfunk/mkdocs-material:9.8.2

themes: ## Copy the preset themes to the API, after editing them
	cp web/src/lib/themes.json api/src/erclair_api/instance/themes.json

# --- Quality -----------------------------------------------------------------

lint: lint-python lint-types lint-web lint-docker lint-helm ## All checks: ruff, ty, web typecheck and Biome, hadolint, helm

lint-python: ## Ruff lint and format check
	$(RUFF) check .
	$(RUFF) format --check .

lint-types: ## Type-check api and worker with ty
	$(TOOLS) test-api uv run --locked ty check src
	$(TOOLS) test-worker uv run --locked ty check src

lint-web: ## Web typecheck and Biome
	docker compose --profile tools build web-tools
	$(TOOLS) web-tools pnpm typecheck
	$(TOOLS) web-tools pnpm lint

lint-docker: ## Hadolint on every Dockerfile
	for f in api worker web e2e docs; do $(HADOLINT) - < $$f/Dockerfile || exit 1; done

lint-helm: ## Lint and render the Helm chart
	$(HELM_SH) 'helm repo add seaweedfs https://seaweedfs.github.io/seaweedfs/helm; \
		helm repo add groundhog2k https://groundhog2k.github.io/helm-charts/; \
		helm dependency build deploy/helm; \
		helm lint --strict deploy/helm --values deploy/helm/examples/all-in-one.yaml; \
		helm template erclair deploy/helm --values deploy/helm/examples/all-in-one.yaml >/dev/null; \
		helm template erclair deploy/helm --values deploy/helm/examples/all-in-one.yaml --set tls.enabled=false \
			--set api.env.API_PUBLIC_URL=http://photos.example.com --set seaweedfs.s3.ingress.tls=null >/dev/null'

fmt: ## Auto-fix Python and web lint issues and format
	$(RUFF) check --fix .
	$(RUFF) format .
	cd web && pnpm format

# --- Tests -------------------------------------------------------------------

test: test-api test-worker test-web ## Unit + integration tests, in containers

test-api: ## API tests (throwaway <db>_test database)
	@docker compose up -d postgres >/dev/null 2>&1
	@until docker compose exec postgres pg_isready -q </dev/null >/dev/null 2>&1; do sleep 1; done
	@$(TOOLS) test-api uv run --locked pytest -q $(PYTEST_ARGS)

test-worker: ## Worker tests
	@$(TOOLS) test-worker uv run --locked pytest -q $(PYTEST_ARGS)

test-web: ## Web unit tests (vitest)
	docker compose --profile tools build web-tools
	$(TOOLS) web-tools pnpm test

# Options: PYTEST_ARGS='--headed --lf', E2E_WORKERS=1, PWDEBUG=1
e2e: infra $(ENV_FILES) ## End-to-end tests, on a separate instance (your data untouched)
	@PYTEST_ARGS='$(PYTEST_ARGS)' E2E_WORKERS='$(E2E_WORKERS)' ./scripts/e2e.sh

.PHONY: themes help setup infra dev api worker web docker down reset camera screenshots docs lint lint-python lint-types lint-web lint-docker lint-helm fmt test test-api test-worker test-web e2e
