import { describe, expect, it } from "vitest";

import { PLAYLIST_FILE_MAX, fileIdsForPlaylist } from "./downloadPlaylist";

describe("playlist file size", () => {
  // Spec: 20261223-224409-every-song-list-offers-the-same-download-playlist
  // Proves: a longer list sends the first 200 and says how many were left off
  it("sends the first 200 and counts the rest", () => {
    const list = Array.from({ length: 250 }, (_, i) => `s${i}`);
    const { sent, cut } = fileIdsForPlaylist(list);
    expect(sent).toHaveLength(PLAYLIST_FILE_MAX);
    expect(sent[0]).toBe("s0");
    expect(cut).toBe(50);
  });
});
