# segmentation_research

One-off research runners behind Nomarr's section and mood decisions: each script's docstring
says what it measured, who asked for it, and the result. They are frozen evidence; don't
change their algorithms.

## Data paths

The runners read and write under one research root: `cache/`, `datasets/` and `eval/` live
under it. `research_paths.py` resolves it:

- `research_paths.local.toml` next to the scripts, if it exists. This holds your own machine's
  path and is gitignored.
- otherwise `research_paths.toml` (committed; `research-data` under the repository root).

Shell examples in the docstrings write the root as `$RESEARCH_ROOT`; set it to the same path.

## When you edit

- A new default path: build it from `research_root()`, never an absolute path.
- A new runner that imports a sibling by bare name: add the name to deptry's DEP001 list in
  `pyproject.toml`.
