import { describe, expect, it } from "vitest";

import type { Song } from "@/lib/songs";

import { strongestTierMoods } from "./moods";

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
