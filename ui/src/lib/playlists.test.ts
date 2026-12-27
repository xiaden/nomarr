import { describe, expect, it } from "vitest";

import { buildQuery } from "./playlists";

describe("Smart playlist rules as a query", () => {
  // Spec: 20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input
  // Proves: quoted values in a smart playlist are read as literal text
  it("quotes a value that would read as part of the query", () => {
    const query = (value: string) => buildQuery([{ id: 1, tag: "title", op: "=", value }], "all");
    expect(query("Android")).toBe("tag:title = Android");
    for (const value of ["and", "OR", "Live and Loud", "(x)"]) expect(query(value)).toBe(`tag:title = "${value}"`);
    expect(query('say "hi"')).toBe('tag:title = "say \\"hi\\""');
  });
});
