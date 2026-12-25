import type { components } from "@/lib/api-schema";
import { type Song, moodsOf } from "@/lib/songs";

export type Tier = "strict" | "regular" | "loose";

const TIERS: Tier[] = ["strict", "regular", "loose"];

/**
 * Each of a song's moods once, under its strongest tier. Tiers are inclusive
 * (a strict mood is also stored as regular and loose), so listing every tier
 * repeats the same mood up to three times.
 */
export function strongestTierMoods(song: Song): Map<Tier, string[]> {
  const seen = new Set<string>();
  const byTier = new Map<Tier, string[]>();
  for (const tier of TIERS) {
    const fresh = moodsOf(song, tier).filter((mood) => !seen.has(mood));
    fresh.forEach((mood) => seen.add(mood));
    byTier.set(tier, fresh);
  }
  return byTier;
}

/** Moods for a list row: strongest tier first, with the negations ("Not happy") left out. */
export function rowMoods(song: Song, limit = 3): { mood: string; tier: Tier }[] {
  const out: { mood: string; tier: Tier }[] = [];
  const byTier = strongestTierMoods(song);
  for (const tier of TIERS) {
    for (const mood of byTier.get(tier) ?? []) {
      if (!/^not\b/i.test(mood)) out.push({ mood, tier });
    }
  }
  return out.slice(0, limit);
}

type MoodCount = components["schemas"]["MoodTierCountItemResponse"];
type Side = { mood: string; songs: number };

/** Moods that say something was not found; they stand on the left of the chart. */
const ABSENCE = /^(not\b|instrumental only$)/i;

/**
 * One row per mood and its opposite, ordered by the mood's name: "Not happy" on the left, "Happy" on the right.
 * A side no song has yet counts 0; a mood without an opposite has a row of its own.
 */
export function moodPairs(counts: MoodCount[], tier: Tier): { left: Side | null; mood: Side }[] {
  const songs = new Map(counts.map((item) => [item.mood, item[tier]]));
  const side = (name: string): Side => ({ mood: name, songs: songs.get(name) ?? 0 });
  const rows = new Map<string, { left: Side | null; mood: Side }>();
  for (const { mood, opposite } of counts) {
    if (!opposite) {
      rows.set(mood, { left: null, mood: side(mood) });
      continue;
    }
    const [left, right] = [mood, opposite].sort(
      (a, b) => Number(ABSENCE.test(b)) - Number(ABSENCE.test(a)) || a.localeCompare(b),
    );
    rows.set(right, { left: side(left), mood: side(right) });
  }
  return [...rows.values()].sort((a, b) => a.mood.mood.localeCompare(b.mood.mood));
}
