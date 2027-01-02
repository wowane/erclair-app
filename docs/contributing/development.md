# Development

Set up a [local stack](../getting-started/local-development.md) first. `AGENTS.md`, at the root of the repository, holds the rules for contributors: read it before changing anything. This page is the working summary.

## Repository

```text
web/       Next.js interface
api/       Flask API and database migrations
worker/    Ingest worker
e2e/       End-to-end tests (pytest and Playwright)
deploy/    Monitoring
docs/      This documentation
scripts/   Infrastructure helpers, simulated camera, demo data, screenshots
```

`web/`, `api/`, `worker/` and `e2e/` each have their own manifest and lockfile.

## Commands

```bash
make help          # the main targets
make lint          # ruff, ty, web type check, Biome, hadolint, helm
make fmt           # fix formatting and what can be fixed
make test          # unit and integration tests, in containers
make e2e           # end-to-end tests
cd web && pnpm build
```

`make lint` and `make test` only need Docker. `make e2e` needs `make setup`.

## Tests

Write each test at the lowest level that can catch the bug.

| Level | Where | Runs against |
|---|---|---|
| Unit | `api/tests/unit`, `worker/tests`, `web/src/**/*.test.ts` | Pure code; fake SFTPGo and S3 transports |
| Integration | `api/tests/integration` | Flask and a migrated PostgreSQL; fake SFTPGo and S3 |
| End to end | `e2e/tests` | The whole chain, from FTP to a browser, desktop and phone width |

- Integration tests only use a database whose name ends in `_test`, recreated on each run.
- `make e2e` starts a second instance of the apps (database `<db>_e2e`, its own ingest area, a library bucket ending in `-e2e`, ports 5101 and 3101): your data and your running apps are untouched. Logs go to `e2e/apps.log`.
- Its e-mails go to the local Mailpit (http://localhost:8025), whatever `api/.env` says.
- Useful options: `make e2e PYTEST_ARGS="--headed --lf"`, `E2E_WORKERS=1`, `PWDEBUG=1`.
- Warnings are errors.
- End-to-end tests select elements by id, role and structure, never by wording, and do not sleep for fixed durations.

## Before handing back

1. `make lint` and `make test`.
2. `cd web && pnpm build`.
3. `make e2e`.
4. For interface changes: check desktop and 390 px, with no horizontal scroll.
5. For visible changes to the documented screens: `make screenshots`.

## Conventions

- **English** everywhere in the repository.
- Interface copy lives in `web/src/i18n/`, in English and French.
- Commits: `<type>(<scope>): <summary>` with `feat`, `fix` or `chore`; lower case, imperative, no final period, 64 characters at most.
- Work on a branch. Commit bodies and pull request descriptions have three parts: Description, Changes, Tests.
- A new variable carries its app's prefix, appears in that app's `.env.example`, on the status page, and in its [service page](../services/index.md).
- A new metric is tested and listed in `deploy/monitoring/README.md`.

## CI and releases

GitHub Actions runs `.github/workflows/ci.yml`, which chains one workflow per stage:

| Stage | Workflow | What it does | Runs on |
|---|---|---|---|
| Quality | `quality.yml` | ruff, ty, hadolint, helm, web types and Biome, strict build of this documentation | Pull requests, `main` |
| Test | `test.yml` | Unit and integration tests of the API, tests of the worker and the web app; starts once Quality has passed | Pull requests, `main` |
| Gate | `ci.yml` | Succeeds only if Quality and Test did: the status check to require on `main` | Pull requests, `main` |
| Review | `review.yml` | Claude reviews the changes, on the side | Pull requests |
| Build | `build.yml` | Builds and pushes the images | `main` |
| Release | `release.yml` | release-please, then the release images | `main` |

- A new push to a pull request cancels its previous run. Runs on `main` are never cancelled.
- A push to `main` also builds the images `ghcr.io/wowane/erclair-app/erclair-<service>:latest`, overwriting the previous ones. Only the head of `main` takes the tag.
- [release-please](https://github.com/googleapis/release-please) keeps a release pull request up to date from the commits on `main`. Its checks wait for **Approve workflows to run**.
- Merging the release pull request creates the tag, the GitHub release and the images `ghcr.io/wowane/erclair-app/erclair-<service>:vX.Y.Z`.

End-to-end tests are not part of the CI: run `make e2e`.

### Claude review

Claude reads the diff (lockfiles excluded) and the repository, with `AGENTS.md` as the reference, and lists the problems it finds in a comment, updated while it works. Each push gets a new comment. The summary of the workflow run shows the actions it took and the cost.

- It is advice: `Gate` does not wait for it, and a slow or failed review does not block the merge.
- Pull requests from forks and bots are not reviewed.
- Claude can only read files and update its comment, which `claude-code-action` creates (`track_progress`).
- The model and the instructions are in `review.yml`.
- It needs the repository secret `CLAUDE_CODE_OAUTH_TOKEN`, created with `claude setup-token`. Reviews count towards the usage of that Claude subscription.

## Documentation

Markdown in `docs/`, built with MkDocs Material (`mkdocs.yml`).

```bash
make docs                                            # live preview on http://localhost:8000
docker build -f docs/Dockerfile -t erclair-docs .    # the site as an image: port 8080, health check /healthz
```

- Write in English, and describe only what ships today.
- Check each statement against the code, and run the commands you document.
- Give variables as `KEY=value` blocks that can be copied.
- Update the page in the same pull request as the behaviour it describes.

## Add a preset theme

The themes offered in [Customization](../administration/customization.md#colours) are defined in the code. To add one:

1. add an entry to `web/src/lib/themes.json`, with an id and every colour of the other palettes (and `mail` only if e-mails should not use the main colour);
2. run `make themes` to copy the file to the API;
3. name it in `web/src/i18n/fr/branding.ts` and `en/branding.ts`.

`web/src/lib/themes.test.ts` fails when a step is missing or a contrast is too low.
