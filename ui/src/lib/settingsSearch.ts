import { SECTIONS, type SectionId, type SettingsEntry } from "@/copy/settings";

export interface SettingsHit {
  entry: SettingsEntry;
  sectionLabel: string;
}

const label = (id: SectionId) => SECTIONS.find((section) => section.id === id)?.label ?? id;

/**
 * Settings entries that match what was typed: every word must appear in the section's name, the control's title, its
 * help text or one of its button texts, in any order and any case. An empty search finds nothing, so the sections show.
 */
export function searchSettings(entries: readonly SettingsEntry[], query: string): SettingsHit[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (words.length === 0) return [];
  return entries
    .map((entry) => ({ entry, sectionLabel: label(entry.section) }))
    .filter(({ entry, sectionLabel }) => {
      const hay = [sectionLabel, entry.title, entry.help, ...(entry.words ?? [])].join(" ").toLowerCase();
      return words.every((word) => hay.includes(word));
    });
}
