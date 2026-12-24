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

| Area      | Holds                                                                                                                                              |
| --------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| Home      | First-run setup; then the pipeline: a status line, what needs you, and five steps (Read files, Analyse, Calibrate, Write tags, Prepare search) that open to their explanation, live progress and controls |
| Explore   | Browse and search, similar tracks, text search, collection insights                                                                                |
| Playlists | Smart and personal playlists, mood mixes, playlist import                                                                                          |
| Curate    | Genre checks by sound, tag curation (rename, merge, split, edit), song edits, Seasonal, and Formats                                                |
| Research  | A landing of links: Experiments (Compare, Duels, Moods) and Under the hood (Score charts, Cut-offs in Expert, Models, Inspect a song)             |
| Settings  | The gear in the top bar. Sections in the URL (`?section=`): Libraries, Analysis, Playlists and Navidrome, Connections, Indexes, App, Maintenance; a search over every control |

There is no Pipeline area: Home is the pipeline, and `/pipeline` is gone.

Every control exists once as a component and is imported wherever it shows.
Home's step panels and Settings use the same write mode, auto-write, watch,
scan, workers, GPU memory, calibrate, apply and prepare-search controls;
`ui/src/copy/pipeline.tsx` (`CONTROLS`) holds their wording for both, and
Settings search reads the same copy. A control carries `data-control="<id>"`,
so search and links (`?section=indexes`, `?focus=<id>`) can scroll to it.
Settings has one list of search indexes (library map, sound neighbours, mood
mix, section index, mood subspaces, the similar-song vectors per model and
the text search vectors), each with its state and a Rebuild. Text search
status and its Build/Stop live in one hook (`ui/src/lib/textSearch.ts`) used
by Home, Settings and Explore.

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

## Visual rules (2026-12-22 review)

Decided by the maintainer after the UI review (`ui-review/REPORT.md`):

- In Simple, a surface's Advanced layer shows as a collapsed "Advanced" row
  that owns its container; opening it is remembered. Every rebuild, clear,
  restart and other destructive control sits behind Advanced, in a Danger
  zone where it is destructive.
- Solid accent is for the one primary action of a view and for progress.
  Explain triggers are muted with an accent icon; per-row destructive
  buttons are ghost icons that turn red on hover or focus.
- Type scale 12 / 14 / 16 / 18 / 20 / 24 px: card titles 18, section
  titles 20. Text meets WCAG AA (4.5:1) in both themes; `faint` is for
  disabled or decorative text only, secondary text uses `muted`.
- Destructive actions can be undone (one rule for all, not a mix of
  confirms and undo). Write-mode changes ask to confirm; watch mode
  changes at once.
- Home shows the pipeline: a status line, what needs you, and the steps. There is no separate next-step line.
- On a phone, more than four tabs become a select. The current tab is in
  the URL (`?tab=`). Tap targets are at least 24 px (44 px for primary
  actions on touch).
- Content is 1,024 px wide, except data views (Curate lists, Library charts,
  Calibration), which go to about 1,280 px.
- "Pin" is named "Show in Simple".
- Waiting and failure are always visible: one shared status component
  (loading, empty, error, done), an activity dot in the top bar when live status is
  reconnecting, indeterminate bars when a total is unknown.
- App shell: one top bar. The five areas are text tabs on the left (current
  one in bold with an underline, `aria-current="page"`); Settings is a gear
  at the right, after the activity line, the Simple/Expert segmented control
  and the theme button. No sidebar. Below `md` the five areas move to a
  bottom bar (44 px targets); the top bar keeps the logo, the mode control,
  the activity dot, the theme button and the gear, so Settings and
  Simple/Expert stay reachable. The player bar rides above the bottom bar and
  page content gets bottom padding so nothing is hidden. The activity line
  links to Home. Chosen by over a narrow rail or a
  sidebar-only layout; the bottom bar came with the 2026-12-24 layout.

## Visual direction: Warm Room (chosen 2026-12-22)

Chosen by the maintainer: "it's just the current theme but better". Tokens live in
`ui/src/styles.css`; `ui/src/lib/theme.test.ts` checks their contrast.

| token | dark | light |
|---|---|---|
| bg / surface / raised | `#14110f` / `#1c1815` / `#262019` | `#f7f2ea` / `#fffdf9` / `#f0e8dc` |
| hover | `#302921` | `#e8dece` |
| line (row rules) / edge (3:1) | `#2f2822` / `#7a6b5a` | `#e9dfd0` / `#8c7b68` |
| text / muted / faint | `#f1e8dc` / `#b2a595` / `#938677` | `#2a231c` / `#6a5d4f` / `#70675f` |
| accent / hover / ink | `#e2a656` / `#ebb468` / `#1a140d` | `#8d5a20` / `#7a4c19` / `#fffdf9` |
| calm / alert | `#7cc0ae` / `#ee7f64` | `#2b705f` / `#a63f27` |

- Shape: card 16 px, control 10 (`rounded-lg`), chips and genre pills fully
  round, panel 20. Cards are separated by tone (surface on bg, raised inside),
  not outlines. Advanced keeps its dashed outline.
- Elevation, one soft shadow: the song panel and dialogs (`shadow-panel`),
  popovers and toasts (`shadow-pop`), and an upward one on the player bar
  (`shadow-player`). Nothing else casts a shadow.
- Motion tokens: press 120 ms, fast 160, base 200, tab and page 260,
  Explain/Advanced open 260 (close 180), song panel and player bar 320
  (exit 220), live progress 700, collection bars 420 (28 ms apart, first 8).
  Easings: enter `cubic-bezier(.23,1,.32,1)`, drawer `(.32,.72,0,1)`,
  standard `(.4,0,.2,1)`, exit `(.4,0,1,1)`.
- Rules: animate transform, opacity and clip-path (height only on Explain and
  Advanced); press is scale .97; no endless loops (the unknown-total bar sweeps
  3 times, then rests); exits shorter than entrances; the song panel is a
  side panel on desktop and a bottom sheet below 640 px; reduced motion is one
  block in `styles.css` (durations 1 ms, no travel).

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
