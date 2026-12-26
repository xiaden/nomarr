import { describe, expect, it } from "vitest";

import { keepSameSearch, parseQuery } from "./songs";

describe("song search placeholder", () => {
  const list = ["old results"];

  // Spec: 20261222-034755-the-ui-shows-only-the-result-for-the-current-inputs
  // Proves: A superseded response is dropped rather than replacing the displayed result
  it("drops the previous results when the text changed", () => {
    expect(
      keepSameSearch(list, ["songs", "search", { q: "love" }, 0], ["songs", "search", { q: "hate" }, 0]),
    ).toBeUndefined();
  });
});

describe("search prefixes", () => {
  // Spec: 20261226-060352-in-the-search-box-a-and-al-take-one-word-or-several-in-quotes
  // Proves: Everything else typed is searched for as text.
  it("takes one word after a: as the artist and keeps the other words as text", () => {
    expect(parseQuery("a:ajr old")).toEqual({ artist: "ajr", q: "old" });
    expect(parseQuery("a:ajr al:neotheater")).toEqual({ artist: "ajr", album: "neotheater" });
  });

  // Spec: 20261226-060352-in-the-search-box-a-and-al-take-one-word-or-several-in-quotes
  // Proves: A quote that is not closed yet counts to the end, because the search runs while the user types.
  it("takes a quoted value of several words whole", () => {
    expect(parseQuery('a:"two words" al:"the best of" live')).toEqual({
      artist: "two words",
      album: "the best of",
      q: "live",
    });
    expect(parseQuery('a:"two wor')).toEqual({ artist: "two wor" });
  });

  // Spec: 20261226-060352-in-the-search-box-a-and-al-take-one-word-or-several-in-quotes
  // Proves: Everything else typed is searched for as text.
  it("leaves words that merely contain a: alone", () => {
    expect(parseQuery("data:set a:x")).toEqual({ artist: "x", q: "data:set" });
  });
});
