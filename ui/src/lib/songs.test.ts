import { describe, expect, it } from "vitest";

import { keepSameSearch } from "./songs";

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
