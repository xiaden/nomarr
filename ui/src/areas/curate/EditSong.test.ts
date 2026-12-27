import { describe, expect, it } from "vitest";

import { fieldValues } from "./EditSong";

// A ";" inside a title or album is text, not a separator.
describe("Edit one song: field text to tag values", () => {
  // Spec: 20261224-111040-a-semicolon-inside-a-single-tag-value-is-part-of-the-text
  // Proves: Editing a song keeps a semicolon inside a tag that holds one value, such as the title
  it("keeps a semicolon inside a single-valued tag", () => {
    expect(fieldValues("title", "Rock; Paper", ["Rock; Paper"])).toEqual(["Rock; Paper"]);
    // The display artist is one value too, also when it had no ";" before; the artists list is not.
    for (const key of ["title", "artist", "album"]) {
      expect(fieldValues(key, "New; Guest", ["Old"])).toEqual(["New; Guest"]);
    }
    expect(fieldValues("artists", "New; Guest", ["Old"])).toEqual(["New", "Guest"]);
  });
});
