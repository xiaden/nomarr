# E2E tests

Playwright checks of a running Nomarr image through the web UI (`ui/`). The
workflow (`.github/workflows/e2e.yml`) is manual-only (`workflow_dispatch`):
it starts the image for the commit with PostgreSQL, scrapes the
auto-generated admin password from the container log, and runs Chromium.

| Spec | What it proves |
| --- | --- |
| `smoke.spec.ts` | `/api/v1/info` contract; GPU health answers; all seven areas open with no failing API call |
| `setup.spec.ts` | Adding a library through Setup starts analysis; watch mode changes from Pipeline |
| `no-gpu-fallback.spec.ts` | GPU health stays usable on CPU-only machines |

## Running locally

Start a fresh stack (an empty library root is best: `setup.spec.ts` adds a
library under it, so it fails if an existing library already covers the root),
for example `docker compose -f docker/compose.yaml up -d` (the first start logs an auto-generated admin password: `docker compose -f docker/compose.yaml logs nomarr`). Never point it at a real music library. Then:

```bash
cd e2e
npm ci
npx playwright install chromium   # once
E2E_BASE_URL=http://localhost:8356 \
E2E_WEB_PASSWORD=<admin password> \
NOMARR_CONTAINER_NAME=<app container> \
npx playwright test --project=chromium
```

| Variable | Default | Purpose |
| --- | --- | --- |
| `E2E_BASE_URL` | `http://localhost:8356` | Where Nomarr is served |
| `E2E_WEB_PASSWORD` | required | Admin password for login |
| `NOMARR_CONTAINER_NAME` | `nomarr` | Container `setup.spec.ts` streams the fixture library into with `docker exec` (skipped without Docker access) |
| `E2E_LIBRARY_ROOT` | `/media` | The container's library root (`NOMARR_LIBRARY_ROOT`) |

The fixture library is `tests/fixtures/library/good` in this checkout. The
production image carries no `tests/`, so `setup.spec.ts` streams the folder
into the container itself (tar over `docker exec`, as the container's user).
