/**
 * Settings fields and explanation copy. Drafted from config_schema.py and the
 * code paths behind each key; awaiting the user's review.
 */
import type { ReactNode } from "react";

import { CONTROLS, type ControlId } from "./pipeline";
import { LIDARR_INTRO, LIDARR_KEY_HELP, LIDARR_TITLE } from "./lidarr";

export type FieldKind = "text" | "secret" | "number" | "boolean";
export interface SettingField {
  key: string;
  label: string;
  help: ReactNode;
  kind: FieldKind;
  placeholder?: string;
}
export interface SettingGroup {
  id: string;
  /** The Settings section the group is shown in. */
  section: SectionId;
  title: string;
  /** Power settings sit behind an Advanced layer. */
  advanced?: boolean;
  intro?: ReactNode;
  fields: SettingField[];
}

export const SETTING_GROUPS: SettingGroup[] = [
  {
    id: "playlist-files",
    section: "navidrome",
    title: "Playlist files",
    fields: [
      {
        key: "m3u_output_path",
        label: "Save playlist files to",
        help: "A folder inside your library where generated .m3u files are written. Leave empty to only offer downloads.",
        kind: "text",
        placeholder: "Playlists",
      },
    ],
  },
  {
    id: "spotify",
    section: "connections",
    title: "Spotify",
    fields: [
      {
        key: "spotify_client_id",
        label: "Spotify client ID",
        help: "Lets playlist import read Spotify links. Create an app at developer.spotify.com to get one.",
        kind: "text",
      },
      {
        key: "spotify_client_secret",
        label: "Spotify client secret",
        help: "Stored on the server and never shown again.",
        kind: "secret",
      },
    ],
  },
  {
    id: "lidarr",
    section: "connections",
    title: LIDARR_TITLE,
    intro: LIDARR_INTRO,
    fields: [
      {
        key: "lidarr_enabled",
        label: "Connect to Lidarr",
        help: "Off by default. Nothing about Lidarr appears elsewhere in Nomarr until this is on.",
        kind: "boolean",
      },
      {
        key: "lidarr_url",
        label: "Lidarr address",
        help: "Where Lidarr answers, for example http://lidarr:8686",
        kind: "text",
        placeholder: "http://lidarr:8686",
      },
      { key: "lidarr_api_key", label: "Lidarr API key", help: LIDARR_KEY_HELP, kind: "secret" },
      {
        key: "lidarr_path_map",
        label: "Lidarr path mapping",
        help: 'Leave this empty at first: Nomarr looks under Lidarr\'s own root folders. Fill it in only if songs Lidarr does have come back as "Not in your Lidarr library". Comma-separated lidarr:nomarr prefix pairs, e.g. /data/media/music:/music',
        kind: "text",
      },
      {
        key: "lidarr_add_artists",
        label: "Add missing artists to Lidarr",
        help: "Lidarr only searches for artists it has. With this on, sending a song whose artist it lacks adds that artist, unmonitored, if exactly one artist has the folder's name. The search starts once Lidarr has scanned the folder.",
        kind: "boolean",
      },
    ],
  },
  {
    id: "personal",
    section: "navidrome",
    title: "Personal mixes",
    advanced: true,
    intro:
      "The Navidrome plugin makes these every day for each listener. It knows what they play; Nomarr fills the mixes with songs that sound like it.",
    fields: [
      {
        key: "pp_backbone_id",
        label: "Backbone",
        help: "Which embedding backbone decides what “sounds like” means.",
        kind: "text",
      },
      {
        key: "pp_half_life_days",
        label: "Recency half-life (days)",
        help: "A play this many days ago counts half as much as one today.",
        kind: "number",
      },
      { key: "pp_max_songs", label: "Songs per mix (max)", help: "Longest a generated mix gets.", kind: "number" },
      {
        key: "pp_min_songs",
        label: "Songs per mix (min)",
        help: "A mix with fewer songs than this is not created.",
        kind: "number",
      },
      {
        key: "pp_max_genre_playlists",
        label: "Genre mixes (max)",
        help: "Cap on genre-focused mixes per run.",
        kind: "number",
      },
      {
        key: "pp_max_clusters",
        label: "Taste clusters (max)",
        help: "How many distinct corners of someone's taste are followed.",
        kind: "number",
      },
      {
        key: "pp_genre_families",
        label: "Genre families",
        help: "Which genre tags share a mix. Write it as Family: keyword, keyword | Family: … A tag joins the first family with a keyword that starts one of its words (Melodic Death Metal → Metal), so put specific families before broad ones. Tags with no keyword join the family their songs usually also carry. Leave it empty for one mix per tag.",
        kind: "text",
      },
      {
        key: "seasonal_windows",
        label: "Season dates",
        help: "When each season's mix is built. Leave it empty for the usual radio dates, or write season: MM-DD to MM-DD | season: … for the ones you want to change. The seasons are new_year, valentines, mardi_gras, st_patricks, fourth_of_july, oktoberfest, halloween and christmas. An end before the start runs into the next year (12-20 to 01-05), and easter-47 is the day 47 days before Easter. Whether a season's songs also play the rest of the year is set in Curate, under Seasonal.",
        kind: "text",
      },
      {
        key: "pp_artist_repeat_step",
        label: "Artist spread",
        help: "Each song already in a mix from an artist pushes that artist's next song this share of the mix further back (0.18 = 9 places in a 50-song mix). Applies to every mix, Instant Mix and mood mixes. 0 turns it off.",
        kind: "number",
      },
      {
        key: "mood_mix_half_life_days",
        label: "Mood mix memory (days)",
        help: "Nightly mood mixes start from what someone played lately in that mood. A play this many days old counts half as much as one today.",
        kind: "number",
      },
    ],
  },
];

export const MODES_HOW: ReactNode = (
  <>
    Simple mode hides power tools such as thresholds, index rebuilds and raw scores, so the everyday controls stay
    uncluttered. Expert mode shows them. Open an Advanced section in Simple mode and it stays open; in Expert mode,
    &ldquo;Show in Simple&rdquo; does the same. Every area is reachable in both modes.
  </>
);

export const DANGER_ZONE_INTRO: ReactNode = (
  <>These are rarely needed and hard to take back. Each one asks you to confirm first.</>
);

export const API_KEY_HOW: ReactNode = (
  <>
    The API key lets other programs (scripts, other music tools) use Nomarr's <code>/api/v1</code> endpoints (similar
    tracks and playlist generation). Anyone with it can control Nomarr, so keep it private. Nomarr shows a key only when
    it makes it, and making a new one stops the old one working at once.
  </>
);

export const CLEAN_NOM_HOW: ReactNode = (
  <>
    Removes <code>nom:</code> tags Nomarr didn't produce itself — leftovers from older versions or other tools that were
    read back from your files. Nomarr's current mood tags stay. Affected songs are queued so their files are rewritten
    without the leftovers.
  </>
);

export const CLEAR_LIBRARY_HOW: ReactNode = (
  <>
    Removes every song, tag, vector and scan from Nomarr, for a full re-import. Your libraries and settings stay, and so
    do research votes and the genres you chose to keep. Season marks and duplicates you kept go with the songs; the
    re-acquire list is rebuilt from your files when they are scanned and analysed again. Nothing is deleted from your
    music files. Running work stops first; the next scan starts again from scratch. This can't be undone.
  </>
);

export const RESTART_HOW: ReactNode = (
  <>Restarts the Nomarr server. Running jobs stop and resume afterwards; the page reconnects by itself.</>
);

const LICENSE_LINK = "https://creativecommons.org/licenses/by-nc-sa/4.0/";
const AGPL_LINK = "https://www.gnu.org/licenses/agpl-3.0.html";

/** Licences card. */
export const LICENSES: { title: string; body: ReactNode }[] = [
  {
    title: "Nomarr",
    body: (
      <>
        Free software under the{" "}
        <a className="text-accent hover:underline" href={AGPL_LINK} target="_blank" rel="noreferrer">
          GNU AGPL v3 or later
        </a>
        . Anyone who runs Nomarr as a service for others must give those users its complete source.
      </>
    ),
  },
  {
    title: "Analysis models",
    body: (
      <>
        The models that tag your music are the{" "}
        <a
          className="text-accent hover:underline"
          href="https://essentia.upf.edu/models.html"
          target="_blank"
          rel="noreferrer"
        >
          Essentia models
        </a>{" "}
        by the Music Technology Group, Universitat Pompeu Fabra, licensed{" "}
        <a className="text-accent hover:underline" href={LICENSE_LINK} target="_blank" rel="noreferrer">
          CC BY-NC-SA 4.0
        </a>
        . They may not be used commercially. For a commercial licence, contact the MTG.
      </>
    ),
  },
  {
    title: "Modified models",
    body: (
      <>
        On the GPU, Nomarr runs adapted versions of the Essentia models, under the same licence. Each one combines a
        model with its mood and style classifiers in a single graph, which also computes the spectrogram. The musicnn
        version also runs in half precision, and two of its layers are rewritten as an equivalent matrix product. The
        full list of changes is in <code>models/README.md</code> and in each graph's <code>pipeline.json</code>.
      </>
    ),
  },
  {
    title: "Text search model",
    body: (
      <>
        Search by description uses the vibe-embed model by Divi19 (Apache-2.0). It is built from EfficientAT (MIT) and
        Qwen3-Embedding-0.6B (Apache-2.0), and was trained on CC0, CC BY and public-domain songs. Nomarr does not change
        its files; they are downloaded as they are and checked. The Essentia licence does not cover it. The credit list
        for the training songs is <code>CREDITS.csv</code> in the model folder (<code>models/vibe/</code>); the licences
        are in <code>NOTICE</code>.
      </>
    ),
  },
  {
    title: "Holiday song list",
    body: (
      <>
        The list of well-known holiday songs is built from{" "}
        <a
          className="text-accent hover:underline"
          href="https://en.wikipedia.org/wiki/Category:Holiday_songs"
          target="_blank"
          rel="noreferrer"
        >
          Wikipedia
        </a>{" "}
        (CC BY-SA 4.0), with radio staples added by hand. The list is under the same licence.
      </>
    ),
  },
  {
    title: "Essentia library",
    body: (
      <>
        Audio decoding uses Essentia (AGPL-3.0), built from a fork that fixes a memory leak in its audio loader. Every
        third-party licence is listed in <code>NOTICE</code>.
      </>
    ),
  },
];

/** The Settings sections. The id is the `?section=` in the address; Navidrome and Indexes are linked from other areas. */
export const SECTIONS = [
  { id: "libraries", label: "Libraries" },
  { id: "analysis", label: "Analysis" },
  { id: "navidrome", label: "Playlists and Navidrome" },
  { id: "connections", label: "Connections" },
  { id: "indexes", label: "Indexes" },
  { id: "app", label: "App" },
  { id: "maintenance", label: "Maintenance" },
] as const;
export type SectionId = (typeof SECTIONS)[number]["id"];
export const DEFAULT_SECTION: SectionId = "libraries";

export const SETTINGS_SEARCH_LABEL = "Search settings";
export const SETTINGS_SEARCH_PLACEHOLDER = "Search settings, such as “write” or “rebuild”";
export const SAME_AS_HOME = "The same controls as on Home. Change them in either place.";
export const settingsFound = (count: number) => (count === 1 ? "1 found" : `${count} found`);
export const SETTINGS_NOTHING_FOUND = "Nothing has that word. Try another, such as “map” or “tags”.";

/** Everything Settings-only a person can press or set, once: the sections render from it and search reads it. */
export interface SettingsEntry {
  id: string;
  section: SectionId;
  title: string;
  help: string;
  /** Button texts, so a search for "rebuild" or "restart" finds the row. */
  words?: readonly string[];
  /** In Simple it sits folded behind Advanced; `fold` is that Advanced layer, opened when a search leads there. */
  fold?: string;
  expert?: boolean;
}

export const LIBRARY_FOLD = "settings.library";
export const ANALYSIS_FOLD = "settings.analysis";
export const INDEXES_FOLD = "settings.indexes";
export const DANGER_FOLD = "settings.danger";

export const LIBRARY_COPY = {
  rename: { title: "Name", help: "What this library is called in Nomarr." },
  remove: {
    title: "Remove this library",
    help: "Forgets the songs and their analysis. Your files stay.",
    confirmTitle: (name: string) => `Remove ${name}?`,
    confirmBody:
      "Nomarr forgets this library, its analysis, and its season marks and kept duplicates. Your music files are not touched.",
  },
  add: { title: "Add a library", help: "Another music folder." },
} as const;

export const INDEXES_COPY = {
  intro:
    "Lookup tables that make search and mixes fast. Nomarr builds and updates them by itself. Rebuild one only if its results look wrong.",
  rows: {
    map: { title: "Library map", help: "Where each song sits on the map. Drawn again by itself as songs are added." },
    mood: { title: "Mood mixes", help: "Used by mixes that start from a song and a mood." },
    sound: { title: "Sounds like its genre", help: "Used by the genre check in Curate." },
    sections: { title: "Song sections", help: "Used by Compare in Research." },
    subspaces: { title: "Mood subspaces", help: "Used by the mood experiments in Research." },
    vectors: { title: "Similar songs", help: "Used by Find similar, Song to song and Blend." },
    vibeVectors: { title: "Song descriptions", help: "Used by search by description to find songs quickly." },
    textSearch: {
      title: "Search by description",
      help: "Makes the vectors for text search. Same as Prepare search on Home.",
    },
  },
  states: { current: "Current", building: "Building", missing: "Not built", error: "Failed" },
  promote: {
    title: "Move new vectors into the index",
    help: "Normally happens by itself. Moves every newly made vector into the stored set and its index.",
    nothing: "Nothing is waiting.",
  },
  layout: {
    title: "Library map layout",
    help: "Which sound model the map is drawn from, and how far the edges are clipped.",
    words: ["Rebuild with these settings"],
  },
  map: { model: "Sound model", layout: "Layout", clip: "Edge clip", clipHelp: "0 to 0.2. Empty keeps the default." },
} as const;

export const NAVIDROME_COPY = {
  connection: {
    title: "Connect to Navidrome",
    help: "Address and API key.",
    key: "In Navidrome (0.65.0 or newer), signed in as an admin, open Players & API keys, add a player for Nomarr or pick one, choose Generate API key, copy the key and save. It lets Nomarr ask for a rescan. You can revoke it there at any time.",
    words: ["Save", "Test connection"],
  },
  plugin: {
    title: "Navidrome plugin",
    help: "Signs the plugin in with a one-time code, and lists the plugins signed in.",
    words: ["Create enrolment code", "Sign out"],
  },
  toml: {
    title: "Show Nomarr's tags in Navidrome",
    help: "A few lines to paste into navidrome.toml.",
    words: ["Copy"],
  },
} as const;

export const APP_COPY = {
  mode: {
    title: "Simple or Expert",
    help: "Expert also shows the controls folded under Advanced. Everyday controls are in both.",
  },
  password: {
    title: "Password",
    help: "At least 8 characters. Changing it signs out every other browser.",
    words: ["Change password"],
  },
  signOut: { title: "Sign out", help: "Ends your session in this browser.", words: ["Log out"] },
  intros: { title: "Introductions", help: "Shows the one-time explanations again.", words: ["Replay introductions"] },
  licences: { title: "Licences", help: "Nomarr is free software under the AGPL. The models have their own licence." },
} as const;

export const PASSWORD_COPY = {
  first: "This is the password Nomarr made for you. Choose your own to go on.",
  current: "Current password",
  next: "New password",
  repeat: "New password again",
  different: "The two new passwords are not the same.",
  failed: "The password could not be changed.",
  unchanged: "Your password is still the old one.",
  save: "Save password",
  start: "Save and sign in",
  changed: "Password changed. Every other browser is signed out.",
} as const;

export const MAINTENANCE_COPY = {
  clean: {
    title: "Clean up old nom: tags",
    help: "Removes leftovers from other tools. Those files are written again.",
    words: ["Clean up"],
  },
  restart: { title: "Restart Nomarr", help: "Running work stops and goes on afterwards.", words: ["Restart"] },
  clear: {
    title: "Clear library data",
    help: "Removes every song, tag and vector. Your files stay. Cannot be undone.",
    words: ["Clear"],
  },
  research: {
    title: "Clear research data",
    help: "Removes every vote and experiment. Library data stays. Cannot be undone.",
    words: ["Clear research data"],
  },
} as const;

export const CONNECTIONS_COPY = {
  apiKey: {
    title: "API key",
    help: "For scripts and other tools. Anyone with it can control Nomarr. A new key stops the old one.",
    words: ["Make a key", "New key"],
  },
} as const;

const sharedControls = (section: SectionId, ids: readonly ControlId[], fold?: string): SettingsEntry[] =>
  ids.map((id) => ({
    id,
    section,
    title: CONTROLS[id].title,
    help: CONTROLS[id].help,
    words: CONTROLS[id].words,
    expert: "expert" in CONTROLS[id] ? true : undefined,
    fold: "expert" in CONTROLS[id] ? fold : undefined,
  }));

/** Every row Settings search can find: shared controls, Settings-only controls, config fields and the indexes. */
export const SETTINGS_ENTRIES: readonly SettingsEntry[] = [
  ...sharedControls("libraries", ["writeMode", "autoWrite", "watch", "scan"]),
  ...sharedControls("libraries", ["rescan", "repair"], LIBRARY_FOLD),
  {
    id: "rename",
    section: "libraries",
    title: LIBRARY_COPY.rename.title,
    help: LIBRARY_COPY.rename.help,
    words: ["Rename"],
    fold: LIBRARY_FOLD,
  },
  {
    id: "remove",
    section: "libraries",
    title: LIBRARY_COPY.remove.title,
    help: LIBRARY_COPY.remove.help,
    words: ["Remove…"],
    fold: LIBRARY_FOLD,
  },
  {
    id: "add",
    section: "libraries",
    title: LIBRARY_COPY.add.title,
    help: LIBRARY_COPY.add.help,
    words: ["Add library"],
  },
  ...sharedControls("analysis", ["workers", "apply", "search"]),
  ...sharedControls("analysis", ["thresholds"], ANALYSIS_FOLD),
  { id: "navidrome", section: "navidrome", ...NAVIDROME_COPY.connection },
  { id: "plugin", section: "navidrome", ...NAVIDROME_COPY.plugin },
  { id: "toml", section: "navidrome", ...NAVIDROME_COPY.toml },
  { id: "apiKey", section: "connections", ...CONNECTIONS_COPY.apiKey },
  ...Object.entries(INDEXES_COPY.rows).map(([id, row]) => ({
    id: `index-${id}`,
    section: "indexes" as const,
    title: row.title,
    help: row.help,
    words: ["Rebuild", "Index"],
  })),
  {
    id: "promote",
    section: "indexes",
    title: INDEXES_COPY.promote.title,
    help: INDEXES_COPY.promote.help,
    words: ["Move"],
    fold: INDEXES_FOLD,
    expert: true,
  },
  {
    id: "map-layout",
    section: "indexes",
    title: INDEXES_COPY.layout.title,
    help: INDEXES_COPY.layout.help,
    words: INDEXES_COPY.layout.words,
    fold: INDEXES_FOLD,
    expert: true,
  },
  { id: "mode", section: "app", ...APP_COPY.mode, words: ["Simple", "Expert"] },
  { id: "intros", section: "app", ...APP_COPY.intros },
  { id: "password", section: "app", ...APP_COPY.password },
  { id: "signOut", section: "app", ...APP_COPY.signOut },
  { id: "licences", section: "app", ...APP_COPY.licences, words: ["Licence", "AGPL"] },
  { id: "clean", section: "maintenance", ...MAINTENANCE_COPY.clean },
  { id: "restart", section: "maintenance", ...MAINTENANCE_COPY.restart, fold: DANGER_FOLD },
  { id: "clear", section: "maintenance", ...MAINTENANCE_COPY.clear, fold: DANGER_FOLD },
  { id: "research", section: "maintenance", ...MAINTENANCE_COPY.research, fold: DANGER_FOLD },
  ...SETTING_GROUPS.flatMap((group) =>
    group.fields.map((field) => ({
      id: field.key,
      section: group.section,
      title: field.label,
      help: typeof field.help === "string" ? field.help : group.title,
      words: [group.title],
      fold: group.advanced ? `settings.${group.id}` : undefined,
      expert: group.advanced ? true : undefined,
    })),
  ),
];
