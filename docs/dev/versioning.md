# Versioning Strategy

How Nomarr numbers releases, tags container images, and what CI does on release.

---

## Overview

Nomarr is **alpha** software and uses **Semantic Versioning** (`MAJOR.MINOR.PATCH`) with relaxed rules before 1.0:

- Breaking changes are allowed in any release before 1.0.
- There is one flat Alembic schema baseline and no upgrade path for installed databases; a database built from an older baseline is recreated (see [migrations.md](migrations.md)).
- Config format changes are possible; call them out in release notes.

From 1.0.0, strict SemVer applies and schema changes need real migrations.

## Where the version lives

- `nomarr/__version__.py` (`__version__`) is the version the running app reports: the API title, `/api/web/info` and the migration runner's "database newer than code" check all read it. During development it carries a PEP 440 dev version (`1.0.0.dev0` for 1.0.0-dev).
- `pyproject.toml` (and `uv.lock`) carry the same string.
- Container image tags are **not** read from either file. They come from the git tag that triggers publication (below).

The three are not kept in step automatically. Before cutting a release, check that `nomarr/__version__.py` and `pyproject.toml` match the tag you are about to push.

## SemVer rules

| Bump | Before 1.0 (`0.MINOR.PATCH`) | From 1.0 |
|---|---|---|
| MAJOR | n/a | breaking API/CLI/config/data change, with a migration guide and prior deprecation warnings |
| MINOR | breaking change or significant new feature | new backward-compatible features, endpoints, optional config |
| PATCH | fixes, small features, docs | fixes and security patches only; no new features or config changes |

What counts as breaking: removing or renaming an API endpoint, response field, CLI command, config option or database column; changing a required parameter, authentication requirement, default value, or how tags are calculated (it breaks reproducibility). Additive changes (new endpoint, optional parameter, new response field, new optional config) are not breaking.

---

## Container images

All publication is driven by `.github/workflows/docker-publish.yml`. It publishes to `ghcr.io/<repo owner>/nomarr` and **never runs on ordinary pushes or PR merges**. Triggers:

| Trigger | Tags published |
|---|---|
| push of tag `vX.Y.Z` (stable) | immutable `sha-<full commit sha>`, plus aliases `vX.Y.Z`, `X.Y.Z`, `X.Y`, `latest` |
| push of tag `vX.Y.Z-<suffix>` (prerelease, for example `v1.0.0-rc.1`) | `sha-<full commit sha>`, plus `vX.Y.Z-<suffix>` and `X.Y.Z-<suffix>` (no `latest`) |
| manual dispatch, channel `preview` or `develop` | `sha-<full commit sha>`, plus the moving alias `preview` or `develop` |
| manual dispatch, channel `none` | `sha-<full commit sha>` only |

Any other tag shape fails the workflow. The `sha-<full commit sha>` image is immutable and is what the E2E workflow tests by default.

A tag push also requires every check named in the repository variable `RELEASE_REQUIRED_CHECKS` (a comma-separated list of check-run names) to have passed on the exact tagged commit; the workflow fails if the variable is unset. `scripts/validate_commit.py` ([validate-commit.md](validate-commit.md)) checks the same thing locally.

### Base image and `BASE_VERSION`

The heavy dependencies (CUDA, Essentia, the locked Python set) live in a separate base image built from `dockerfile.base` (`ghcr.io/<owner>/nomarr-base`, tagged `sha-<sha>`; branch aliases only on explicit opt-in). `BASE_VERSION` at the repo root is the **base image's** version, not the app's. `base-version-bump.yml` opens a PR against `develop` that bumps its patch number whenever `dockerfile.base`, `build_resources/essentia/**`, `build_resources/scripts/**`, `pyproject.toml`, `uv.lock` or `.python-version` change on `develop`.

### Choosing a tag

```yaml
image: ghcr.io/xiaden/nomarr:v1.0.0   # pin a release in production
image: ghcr.io/xiaden/nomarr:latest   # newest stable tag; risky in alpha
```

---

## Release process

1. Make sure the release commit is on `main` (merge `develop` into `main` by PR) and every required check passed for it.
2. Make `nomarr/__version__.py` and `pyproject.toml` agree with the version you are releasing.
3. Tag and push (the tag name drives the image tags):

   ```bash
   git tag -a v0.3.1 -m "Release 0.3.1"
   git push origin v0.3.1
   ```

4. `docker-publish.yml` builds the image and pushes the tags above to GHCR.
5. Verify: `docker pull ghcr.io/xiaden/nomarr:v0.3.1`.

There is no `CHANGELOG.md` yet; describe user-visible and breaking changes in the GitHub release notes.

## CI on pull requests and branches

Workflow files live in `.github/workflows/`. On pushes to `main`, `develop` and `feat/**`, and on pull requests to `main` and `develop` (path-filtered), Backend Quality, Backend Tests and Frontend Checks run. CodeQL runs on pushes and pull requests to `main` and weekly (Wednesdays 05:40 UTC). Docs check runs on non-draft pull requests. E2E is manual. See [CONTRIBUTING.md](../../CONTRIBUTING.md) for the exact commands.

## Related

- [Deployment](../user/deployment.md)
- [Getting Started](../user/getting_started.md)
- [Architecture](architecture.md)
