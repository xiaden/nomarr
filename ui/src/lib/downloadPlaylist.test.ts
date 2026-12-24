import { describe, expect, it } from "vitest";

import { PLAYLIST_FILE_MAX, fileIdsForPlaylist } from "./downloadPlaylist";

describe("playlist file size", () => {
  // Spec: 20261224-111054-the-page-says-when-songs-were-left-out-of-a-playlist-file
  // Proves: When a playlist file holds fewer songs than were asked for, a list is cut to a limit, or songs cannot be found by search yet, the page says how many of all songs are covered.
  it("sends the first 200 and counts the rest", () => {
    const list = Array.from({ length: 250 }, (_, i) => `s${i}`);
    const { sent, cut } = fileIdsForPlaylist(list);
    expect(sent).toHaveLength(PLAYLIST_FILE_MAX);
    expect(sent[0]).toBe("s0");
    expect(cut).toBe(50);
  });
});
