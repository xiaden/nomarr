import { FlaskConical, Home, ListMusic, Settings, Tags, Telescope, type LucideIcon } from "lucide-react";

/** The five areas and Settings: one source for the top bar, the phone's bottom bar and every area page's heading. */
export type AreaKey = "home" | "explore" | "playlists" | "curate" | "research" | "settings";

export const AREAS: readonly { key: AreaKey; path: string; label: string; icon: LucideIcon; blurb: string }[] = [
  { key: "home", path: "/", label: "Home", icon: Home, blurb: "What Nomarr is doing, and what needs you" },
  {
    key: "explore",
    path: "/explore",
    label: "Explore",
    icon: Telescope,
    blurb: "See how your music sits together, and make playlists from what you find.",
  },
  {
    key: "playlists",
    path: "/playlists",
    label: "Playlists",
    icon: ListMusic,
    blurb: "Start from a mood, a song or a few songs.",
  },
  {
    key: "curate",
    path: "/curate",
    label: "Curate",
    icon: Tags,
    blurb: "Check what looks wrong, and edit your tags.",
  },
  {
    key: "research",
    path: "/research",
    label: "Research",
    icon: FlaskConical,
    blurb: "Try new ideas and find better ways of searching. Nothing here is needed day to day.",
  },
  {
    key: "settings",
    path: "/settings",
    label: "Settings",
    icon: Settings,
    blurb: "Every setting and every repair, in one place.",
  },
];

/** What an area says while no library holds a song; a link to Home follows. */
export const NO_MUSIC_YET = {
  explore: "Nothing to explore yet. Add your music on Home and let Nomarr read it, then come back.",
  playlists: "Playlists are made from your songs, and there are none yet. Add your music on Home first.",
  curate: "Nothing to check yet. Add your music on Home and let Nomarr read it, then come back.",
} as const;

export function area(key: AreaKey) {
  const found = AREAS.find((a) => a.key === key);
  if (!found) throw new Error(`unknown area ${key}`);
  return found;
}
