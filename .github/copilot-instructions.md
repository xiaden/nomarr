# Copilot Instructions for Nomarr

## MANDATORY FIRST ACTION

If your environment provides a `nomarr_dev` code-navigation MCP toolset, load it first with tool_search (query "nomarr_dev code navigation") before any other tool call, on every session start. No such server is defined in this repository; without it, use your normal search and edit tools.

> Generic agent policy (artifact logging, ADR workflow, context management) lives
> in `code-intel/instructions/copilot-base.md` when that checkout is present
> (it is not part of this repository). This file contains only Nomarr-specific
> rules. See also `AGENTS.md`.

---

## Development policy

Nomarr is **beta software**. Until 1.0.0 is tagged, breaking changes are allowed and there is one flat Alembic baseline and no installed-database upgrade path: a database built from an older baseline is recreated. When you change contracts and something breaks, fix the breakage by updating callers and tests. Priority is always clean architecture over preserving old code.

**Do break:**

- Change service method signatures to fix layer violations
- Rename modules to match actual responsibilities
- Delete unused code even if recently added
- Refactor workflows to eliminate temporal coupling
- Change database schemas (edit `alembic/versions/001_current_schema_baseline.py` and the ORM model together; do NOT add stacked revisions before 1.0)

**Fix the breakage by:**

- Updating all callers (find every reference to the symbol)
- Running `.venv/bin/ruff check .`, `.venv/bin/mypy nomarr/ --config-file pyproject.toml` and `.venv/bin/lint-imports`
- Updating tests to match new contracts (each test names its specification and quotes the sentence it proves, see `AGENTS.md`)
- Updating the baseline and ORM model together if the schema changes (see `docs/dev/migrations.md`)

**Priority order:**

1. Clean architecture (proper layers, clear contracts)
2. Working code (passes lint + tests)
3. Schema changes land in the single baseline
4. Git history / preserving old code (irrelevant)

---

## Dependency Direction

```
interfaces → facades → services → workflows → components → (persistence / helpers)
```

- **Interfaces** call facades (and services) only
- **Facades** are one domain API each; services never import facades
- **Services** own wiring, call workflows and/or components directly
- **Workflows** orchestrate multi-step use cases, call components and other workflows
- **Components** contain reusable domain logic, call persistence/helpers
- **Persistence/helpers** never import higher layers

Lateral (same-layer) imports are allowed: workflows may call other workflows, components may call other components. Only **upward** imports are forbidden.

Services may skip workflows for simple single-step operations. Workflows exist for multi-step orchestration, not as mandatory pass-through.

Import-linter enforces layer boundaries.

---

## Subsystem Skill Policy

After performing deep research on a **stable, non-churning** subsystem — reading multiple files, tracing call chains, or mapping architecture to answer a question or complete a task — check whether a subsystem orientation skill exists for that area. If not, load the `capture-subsystem` skill and create one before the session ends.

**Trigger condition:** You had to read 5+ files, trace complex topology manually, or reconstruct a mental model from scratch to do the work. The research cost is already paid. Capturing it in a skill costs one more step and saves every future session.

**Do not create a skill for:**
- Code that changes frequently (active refactor, new feature in flight)
- Something already covered by an existing skill
- One-off scripts or tooling

---

## Hard Rules

**Never:**

- Assume causality without evidence.
- Import `essentia` anywhere except `components/ml/audio/ml_audio_comp.py` (MonoLoader audio loading) and `components/ml/audio/ml_preprocess_comp.py` (mel spectrogram preprocessing). Essentia is no longer the ML backend — ONNX is. Essentia is a thin set of functions for audio I/O and preprocessing only.
- Rename primary key or foreign key columns without updating the baseline, the ORM model and every query together
- Let workflows import services or interfaces
- Let helpers import any `nomarr.*` modules
- Read files when directed to dispatch them to subagents. **Pass the file paths — the subagent reads them itself.** Reading the content first wastes tokens and delays dispatch without adding value, while risking adding misaligned intent to the dispatch.
- Read files when given the contents or summary already.
- Read files when tool returns give the context of their use.
