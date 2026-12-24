# Pull Request

## Description

Provide a clear and concise description of what this PR does.

**Fixes:** # (issue number, if applicable)
**Related:** # (related issues or PRs)

## Type of Change

- [ ] Bug fix (non-breaking change which fixes an issue)
- [ ] New feature (non-breaking change which adds functionality)
- [ ] Breaking change (fix or feature that would cause existing functionality to not work as expected)
- [ ] Documentation update
- [ ] Refactoring (no functional changes)
- [ ] Performance improvement
- [ ] Test coverage improvement

## Changes Made

List the key changes:

-
-
-

## Architecture Impact

Which layers are affected? (Check all that apply)

- [ ] `nomarr/interfaces/` - FastAPI routes, DI
- [ ] `nomarr/services/` - Service layer
- [ ] `nomarr/workflows/` - Multi-step orchestration
- [ ] `nomarr/components/` - Reusable domain logic
- [ ] `nomarr/persistence/` - Database access
- [ ] `nomarr/helpers/` - Utility functions
- [ ] `ui/` - React UI
- [ ] `docs/` - Documentation only
- [ ] Other: _____

**Layer boundary violations?**

- [ ] No - all imports follow the architecture rules
- [ ] Yes - see explanation below (requires discussion)

## Testing

**How has this been tested?**

- [ ] Manual testing (describe below)
- [ ] Unit tests added/updated
- [ ] Integration tests added/updated
- [ ] End-to-end tests (Playwright)
- [ ] Tested in Docker environment

**Test environment:**

- OS:
- Docker version:
- GPU:

**Test scenarios:**

1.
2.
3.

## Checklist

**Code Quality:**

- [ ] Python code passes `ruff check` with zero errors
- [ ] Python code passes `mypy` with zero errors
- [ ] Python code passes `ruff format --check .` and `lint-imports` (layer boundaries)
- [ ] UI passes `npm run typecheck --prefix ui && npm run test --prefix ui` (if applicable)
- [ ] All tests pass (including `pytest tests/test_architecture_qc.py -m code_smell`)
- [ ] New or changed tests name the specification they prove and quote its sentence (see `tests/TEST_STRUCTURE.md`)
- [ ] PR targets `develop`
- [ ] Schema changes edit the single baseline and the ORM model together (no stacked revisions before 1.0)
- [ ] Code follows existing patterns and conventions

**Documentation:**

- [ ] Docstrings added/updated for public APIs
- [ ] `readme.md` updated (CI's docs-check requires it when `nomarr/**/*.py` changes)
- [ ] CONTRIBUTING.md updated (if process changes)
- [ ] Architecture docs updated (if structural changes)
- [ ] Inline comments added for complex logic

**Breaking Changes:**

- [ ] This PR introduces breaking changes (explain below)
- [ ] Migration guide provided (if breaking changes)
- [ ] The next major version is the target (breaking changes wait for one)

## ML Model Changes

**(Required if modifying model processing logic)**

- [ ] N/A - No ML model changes
- [ ] Consulted with Music Technology Group, UPF (CC BY-NC-SA 4.0 ShareAlike compliance)
- [ ] Changes do not create derivative works of Essentia models
- [ ] Changes explained below:

## Screenshots/Videos

**(If UI changes)**

Before:

After:

## Performance Impact

- [ ] No performance impact
- [ ] Performance improvement (describe below)
- [ ] Potential performance regression (describe below and justify)

**Details:**

## Additional Notes

Add any other context about the PR here.

## Reviewer Notes

**(Optional) Specific areas you'd like reviewers to focus on:**

-
-
