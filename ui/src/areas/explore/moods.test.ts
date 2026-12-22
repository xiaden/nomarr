import { describe, expect, it } from "vitest";

import type { Song } from "@/lib/songs";

import { rowMoods, strongestTierMoods } from "./moods";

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
  // show each mood once, labelled with its strongest tier.
  it("lists each mood once, under its strongest tier", () => {
    const byTier = strongestTierMoods(song);
    expect(byTier.get("strict")).toEqual(["Happy"]);
    expect(byTier.get("regular")).toEqual(["Not aggressive"]);
    expect(byTier.get("loose")).toEqual(["Calm"]);
  });

  // labels in list chips.
  it("leaves negations out of list rows and puts the strongest first", () => {
    expect(rowMoods(song)).toEqual([
      { mood: "Happy", tier: "strict" },
      { mood: "Calm", tier: "loose" },
    ]);
  });
});
