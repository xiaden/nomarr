# Quality Control System

Nomarr uses layered quality checks to keep architecture, typing, and behavior consistent as the codebase evolves.

---

## QC Goals

The QC system is designed to catch:

- Layering violations
- Type drift
- Broken imports
- Persistence/API drift after refactors

---

## Main QC Checks

CI runs these as independent workflows (see `CONTRIBUTING.md` for the full list and the workflow files under `.github/workflows/`).

### 1. Backend quality (`backend-quality.yml`)

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy nomarr/ --config-file pyproject.toml
.venv/bin/lint-imports
.venv/bin/deptry . --known-first-party nomarr
```

### 2. Architecture QC (ADR-042)

Dependency direction is enforced by the `import-linter` contracts in `pyproject.toml` (`[tool.importlinter]`, 8 contracts). `tests/test_architecture_qc.py` runs them under pytest and adds the rules they cannot express: Essentia is imported only in `components/ml/audio/ml_audio_comp.py` and `ml_preprocess_comp.py`; no dead code (`vulture`, configured under `[tool.vulture]` in `pyproject.toml`); external programs are never run through a shell or a command string. Its tests carry the `code_smell` marker, which the default pytest selection excludes, so select it explicitly:

```bash
.venv/bin/pytest tests/test_architecture_qc.py -v -m code_smell
```

Layers the contracts cover: `nomarr/interfaces/`, `facades/`, `services/`, `workflows/`, `components/`, `persistence/`, `helpers/`.

### 3. Persistence surface checks

Persistence changes should be validated for:

- correct intent-level facade surface in `nomarr/persistence/api/`
- correct repository wiring through the `Database` facade in `nomarr/persistence/db.py`
- no upward imports from persistence into higher layers

---

## QC Reports

### Report Structure

Good QC output should make it obvious:

- what failed
- where it failed
- whether the failure is architectural, typing-related, or behavioral
- what area of the codebase is affected

### Typical follow-up after persistence refactors

When persistence internals change:

1. update the intent facade surface (`api/`) or repository wiring (`database/`)
2. run the backend quality commands above
3. run targeted tests or the full suite as appropriate (`pytest tests/ -m requires_database` needs Docker)
4. run architecture QC to confirm boundaries still hold

That combo catches most refactor gremlins before they escape into the wild.