import { describe, expect, it } from "vitest";

import { fieldValues } from "./EditSong";

// A ";" inside a title or album is text, not a separator.
describe("Edit one song: field text to tag values", () => {
  it("keeps a semicolon inside a single-valued tag", () => {
    expect(fieldValues("title", "Rock; Paper", ["Rock; Paper"])).toEqual(["Rock; Paper"]);
  });

  it("keeps one existing value that contains a semicolon as one value", () => {
    expect(fieldValues("artist", "AC; DC", ["AC; DC"])).toEqual(["AC; DC"]);
  });

  it("splits a multi-valued tag on semicolons", () => {
    expect(fieldValues("genre", "Rock; Pop;", ["Rock"])).toEqual(["Rock", "Pop"]);
  });

  it("clears a tag when the text is empty", () => {
    expect(fieldValues("title", "  ", ["x"])).toEqual([]);
  });
});
