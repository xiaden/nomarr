import { describe, expect, it } from "vitest";

import { fieldValues } from "./EditSong";

// A ";" inside a title or album is text, not a separator.
describe("Edit one song: field text to tag values", () => {
  it("keeps a semicolon inside a single-valued tag", () => {
    expect(fieldValues("title", "Rock; Paper", ["Rock; Paper"])).toEqual(["Rock; Paper"]);
  });
});
