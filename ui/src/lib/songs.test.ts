import { describe, expect, it } from "vitest";

import { keepSameSearch } from "./songs";

// Spec: 20261222-034755-the-ui-shows-only-the-result-for-the-current-inputs
describe("song search placeholder", () => {
  const list = ["old results"];
  it("keeps the previous page while another page of the same search loads", () => {
    expect(keepSameSearch(list, ["songs", "search", { q: "love" }, 0], ["songs", "search", { q: "love" }, 1])).toBe(
      list,
    );
  });

  it("drops the previous results when the text changed", () => {
    expect(
      keepSameSearch(list, ["songs", "search", { q: "love" }, 0], ["songs", "search", { q: "hate" }, 0]),
    ).toBeUndefined();
  });
});
