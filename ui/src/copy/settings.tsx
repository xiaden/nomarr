/**
 * Settings fields and explanation copy. Drafted from config_schema.py and the
 * code paths behind each key; awaiting the user's review.
 */
import type { ReactNode } from "react";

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
  title: string;
  /** Power settings sit behind an Advanced layer. */
  advanced?: boolean;
  intro?: ReactNode;
  fields: SettingField[];
}

export const SETTING_GROUPS: SettingGroup[] = [
  {
    id: "analysis",
    title: "Analysis",
    fields: [
      {
        key: "library_auto_tag",
        label: "Analyse new songs automatically",
        help: "When a scan finds new or changed files, queue them for the models straight away.",
        kind: "boolean",
      },
      {
        key: "library_ignore_patterns",
        label: "Skip these paths",
        help: "Comma-separated patterns scans pass over, e.g. */Audiobooks/*, *.tmp",
        kind: "text",
        placeholder: "*/Audiobooks/*, *.tmp",
      },
    ],
  },
  {
    id: "playlists",
    title: "Playlists and imports",
    fields: [
      {
        key: "m3u_output_path",
        label: "Save playlist files to",
        help: "A folder inside your library where generated .m3u files are written. Leave empty to only offer downloads.",
        kind: "text",
        placeholder: "Playlists",
      },
      {
        key: "navidrome_path_prefix_map",
        label: "Navidrome path mapping",
        help: "Only needed when Navidrome sees your music at a different path. Comma-separated from:to pairs, e.g. /music:/media/music",
        kind: "text",
      },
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
        help: "Only needed when Lidarr sees your music at a different path than Nomarr does. Pairs of lidarr:nomarr prefixes, e.g. /data/media/music:/music",
        kind: "text",
      },
    ],
  },
  {
    id: "workers",
    title: "Workers",
    advanced: true,
    fields: [
      {
        key: "tagger_worker_count",
        label: "Analysis workers",
        help: "How many songs are analysed in parallel (1–8). More workers need more GPU memory.",
        kind: "number",
      },
    ],
  },
  {
    id: "search",
    title: "Similarity search",
    advanced: true,
    intro: "These tune the search index behind “similar tracks”. Changes apply the next time the index is rebuilt.",
    fields: [
      {
        key: "vector_group_size",
        label: "Songs per neighbourhood",
        help: "Target size of each group in the index (5–100). Smaller groups are more precise but rebuild more slowly.",
        kind: "number",
      },
      {
        key: "vector_search_thoroughness",
        label: "Search thoroughness (%)",
        help: "Share of neighbourhoods checked per search (1–100). Higher finds more true neighbours but takes longer.",
        kind: "number",
      },
    ],
  },
  {
    id: "personal",
    title: "Personal mixes",
    advanced: true,
    intro:
      "Personal mixes are built from a Navidrome user's play history: Nomarr finds what they play most and fills playlists with songs that sound like it.",
    fields: [
      {
        key: "pp_enabled",
        label: "Generate personal mixes",
        help: "Turn personal mix generation on.",
        kind: "boolean",
      },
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
        key: "pp_overwrite_playlists",
        label: "Replace mixes each run",
        help: "Off keeps adding to existing mixes instead.",
        kind: "boolean",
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
        help: "When each season's mix is built. Write it as season: MM-DD to MM-DD | season: … The seasons are christmas and halloween; one you leave out keeps its default, and an end before the start runs into the next year (12-20 to 01-05). Songs you mark for a season stay out of every other mix all year.",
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
  {
    id: "developer",
    title: "Calibration development",
    advanced: true,
    fields: [
      {
        key: "calibrate_heads",
        label: "Use development calibration bundles",
        help: "For calibration research: imports versioned *-calibration-v*.json bundles instead of the reference ones. Leave off.",
        kind: "boolean",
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

export const VRAM_HOW: ReactNode = (
  <>
    Nomarr measures how much GPU memory each model needs and uses that to decide how many run at once. Re-measuring is
    worth doing after changing GPU or drivers; it happens the next time analysis starts.
  </>
);

export const CLEAR_LIBRARY_HOW: ReactNode = (
  <>
    Removes every song, tag, vector, scan and the calibration from Nomarr, for a full re-import. Your libraries and
    settings stay, and so do research votes and Curate's kept results. Nothing is deleted from your music files. Running
    work stops first; the next scan starts again from scratch. This can't be undone.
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
    title: "Essentia library",
    body: (
      <>
        Audio decoding uses Essentia (AGPL-3.0), built from a fork that fixes a memory leak in its audio loader. Every
        third-party licence is listed in <code>NOTICE</code>.
      </>
    ),
  },
];
