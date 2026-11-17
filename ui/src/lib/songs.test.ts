import { describe, expect, it } from "vitest";

import { type Song, sharesOf } from "./songs";

function song(tags: Array<[string, string]>): Song {
  return { tags: tags.map(([key, value]) => ({ key, value, type: "string", is_nomarr: true })) } as unknown as Song;
}

describe("sharesOf", () => {
  // shares (nom:share-<class>) shown on the song panel.
  it("reads one share per head, largest first, ignoring other tags", () => {
    const shares = sharesOf(
      song([
        ["nom:share-happy", "38"],
        ["nom:share-high-pitch-vocal", "75"],
        ["nom:mood-strict", "happy"],
        ["nom:share-sad", "38"],
      ]),
    );
    expect(shares).toEqual([
      { slug: "high-pitch-vocal", name: "High-pitch voice", percent: 75 },
      { slug: "happy", name: "Happy", percent: 38 },
      { slug: "sad", name: "Sad", percent: 38 },
    ]);
  });

  it("drops a share whose value is not a number", () => {
    expect(sharesOf(song([["nom:share-happy", "lots"]]))).toEqual([]);
  });
});
