# UI design

The web UI lives in `ui/` (React + TypeScript + Vite). It replaced an earlier
MUI front end, which is gone.

## Purpose

Nomarr is a single-account tool. Everything it can do is reachable, but it is
disclosed progressively so nobody is overwhelmed. The UI should kindle
tinkering and curiosity about how Nomarr works, explaining the bits as you
meet them, while keeping powerful tools available and an "I just want it to
do the thing" happy path.

## Areas

| Area | Holds |
|---|---|
| Home | First-run setup; then plain-language pipeline progress and next steps |
| Pipeline | Libraries, scans, progress, tag writing, file watchers |
| Explore | Browse and search, similar tracks, collection insights |
| Playlists | Navidrome smart and personal playlists, playlist import |
| Curate | Genre checks by sound, tag curation (rename, merge, split, edit), song edits, and Formats (convert a library's audio format, clean container tags) |
| Research | Calibration (histograms, thresholds), compare, duels, moods, tag relations, embeddings and vector store, models and heads, inspect tags |
| Settings | Config, API key, restart, clean `nom:` tags, VRAM probe, licences |

## Disclosure

- One global Simple/Expert switch in the header. New installs start in
  Simple; the choice is remembered. Simple hides power controls only: every
  area stays reachable.
- Every surface has layers: the default view, an **Explain** layer, and an
  **Advanced** layer. A layer opened by hand stays open in either mode.
- Every visible thing explains itself. A capability that becomes available
  for the first time (for example, calibration finishing) gets a one-time
  intro.
- Explanations are written copy, plus live "why" from the user's data in
  three places: why a song has a mood (head scores against calibrated
  thresholds and tier), why tracks are similar (backbone, score, shared moods
  and genres), and what calibration changed (threshold moves, moods gained or
  lost).
- Explanatory copy lives in `ui/src/copy/`, one file per area.

## Happy path

Setup asks for the music folder and whether Nomarr may write tags into files
(and in which mode). After that, everything runs on its own: scan, ML,
calibration, apply, auto-write, Navidrome rescan. Navidrome is offered later
as a Playlists next step.

## Feel

Warm instrument: calm, dark by default with a light theme, generous space,
the music in front, a friendly voice. Desktop-first; Home, pipeline status,
Explore and Playlists also lay out properly on a phone.

## Build

- React + TypeScript + Vite, Tailwind with design tokens, headless
  components (Radix primitives in shadcn-style local components).
- API types generated from the committed backend OpenAPI schema
  (`ui/openapi.json`) into `ui/src/lib/api-schema.d.ts` before every dev
  run, build and typecheck; the generated file is never committed. One
  shared query layer (TanStack Query);
  live status over server-sent events (`/api/web/events`).
- UI preferences (mode, seen intros, open layers) stored server-side per
  account, with a "replay intros" option.
- Backend additions: the event stream, a preferences store
  (`/api/web/preferences`), and per-song mood explanations
  (`/api/web/library/file/{id}/mood-explanation`). The similarity and calibration
  "why" views are built from existing endpoints.
