# UI design

The web UI lives in `ui/`, rebuilt from the ground up in place of the old MUI
`frontend/` (deleted once `ui/` covered everything). Decided with the user on
2026-11-16.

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
| Curate | Tag curation: rename, merge, split, edit |
| Research | Calibration histograms, embeddings and vector store, tag co-occurrence, models and heads, inspect tags |
| Settings | Config, API key, restart, clean `nom:` tags, VRAM probe |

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
- Copy is drafted from code, ADRs and research docs per area and reviewed by
  the user for science and voice.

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
- API types generated from the backend OpenAPI schema; one shared query
  layer; live status over server-sent events.
- UI preferences (mode, seen intros, open layers) stored server-side per
  account, with a "replay intros" option.
- Backend additions: an event stream, a preferences store, and the three
  "why" endpoints.
- Order: foundations, then Home + Pipeline, then the remaining areas.
