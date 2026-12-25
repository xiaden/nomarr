import { describe, expect, it } from "vitest";

import type { Song } from "@/lib/songs";

import { moodPairs, strongestTierMoods } from "./moods";

const tag = (key: string, value: string) => ({ key, value, is_nomarr: true });
// Tiers are inclusive: Happy is strict, so it is stored in all three.
const song = {
  tags: [
    tag("nom:mood-strict", "Happy"),
    tag("nom:mood-regular", "Happy"),
    tag("nom:mood-regular", "Not aggressive"),
    tag("nom:mood-loose", "Happy"),
    tag("nom:mood-loose", "Not aggressive"),
    tag("nom:mood-loose", "Calm"),
  ],
} as unknown as Song;

describe("mood chips", () => {
  // Spec: 20261224-131634-mood-and-tag-charts-count-songs-not-tags
  // Proves: Every count, share and pairing in the charts is a number of songs, and a song counts once however often or in however many tiers it carries a value.
  it("lists each mood once, under its strongest tier", () => {
    const byTier = strongestTierMoods(song);
    expect(byTier.get("strict")).toEqual(["Happy"]);
    expect(byTier.get("regular")).toEqual(["Not aggressive"]);
    expect(byTier.get("loose")).toEqual(["Calm"]);
  });
});

describe("the mood chart", () => {
  const count = (mood: string, regular: number, opposite: string | null) => ({
    mood,
    strict: 0,
    regular,
    loose: regular,
    opposite,
  });

  // Spec: 20261225-230713-the-mood-chart-shows-a-mood-and-its-opposite-in-one-row
  // Proves: The mood chart has one row for a mood and its opposite, in order of the mood's name whatever the counts
  it("puts a mood and its opposite in one row, by name", () => {
    const counts = [
      count("Not happy", 9, "Happy"),
      count("Low-pitch vocal", 7, "High-pitch vocal"),
      count("High-pitch vocal", 6, "Low-pitch vocal"),
      count("Has vocals", 8, "Instrumental only"),
      count("Instrumental only", 4, "Has vocals"),
      count("Happy", 3, "Not happy"),
      count("Captivating", 2, "Not captivating"), // no song is "Not captivating" yet
      count("Calm", 1, null),
    ];
    expect(moodPairs(counts, "regular")).toEqual([
      { left: null, mood: { mood: "Calm", songs: 1 } },
      { left: { mood: "Not captivating", songs: 0 }, mood: { mood: "Captivating", songs: 2 } },
      { left: { mood: "Not happy", songs: 9 }, mood: { mood: "Happy", songs: 3 } },
      { left: { mood: "Instrumental only", songs: 4 }, mood: { mood: "Has vocals", songs: 8 } },
      { left: { mood: "High-pitch vocal", songs: 6 }, mood: { mood: "Low-pitch vocal", songs: 7 } },
    ]);
  });
});
