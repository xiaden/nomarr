import { FlaskConical, Home, ListMusic, Settings, Tags, Telescope, Workflow, type LucideIcon } from "lucide-react";

/** The seven areas: one source for the sidebar and every area page's heading. */
export type AreaKey = "home" | "pipeline" | "explore" | "playlists" | "curate" | "research" | "settings";

export const AREAS: readonly { key: AreaKey; path: string; label: string; icon: LucideIcon; blurb: string }[] = [
  { key: "home", path: "/", label: "Home", icon: Home, blurb: "What's happening, and what to do next" },
  {
    key: "pipeline",
    path: "/pipeline",
    label: "Pipeline",
    icon: Workflow,
    blurb: "Libraries, scans, analysis and tag writing",
  },
  {
    key: "explore",
    path: "/explore",
    label: "Explore",
    icon: Telescope,
    blurb: "Browse, search, and find music that sounds alike",
  },
  {
    key: "playlists",
    path: "/playlists",
    label: "Playlists",
    icon: ListMusic,
    blurb: "Smart playlists from your tags, imports, and Navidrome",
  },
  {
    key: "curate",
    path: "/curate",
    label: "Curate",
    icon: Tags,
    blurb: "Check genres by sound; rename, merge and edit tags",
  },
  {
    key: "research",
    path: "/research",
    label: "Research",
    icon: FlaskConical,
    blurb: "How the models and calibration work",
  },
  { key: "settings", path: "/settings", label: "Settings", icon: Settings, blurb: "Configuration and maintenance" },
];

export function area(key: AreaKey) {
  const found = AREAS.find((a) => a.key === key);
  if (!found) throw new Error(`unknown area ${key}`);
  return found;
}
