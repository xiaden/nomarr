import { describe, expect, it } from "vitest";

import { PLAYLIST_FILE_MAX, fileIdsForPlaylist, leftOutNote } from "./downloadPlaylist";

// Spec: 20261223-224409-every-song-list-offers-the-same-download-playlist
describe("playlist file size", () => {
  it("sends the whole list when it fits", () => {
    expect(fileIdsForPlaylist(["a", "b"])).toEqual({ sent: ["a", "b"], cut: 0 });
  });

  it("sends the first 200 and counts the rest", () => {
    const list = Array.from({ length: 250 }, (_, i) => `s${i}`);
    const { sent, cut } = fileIdsForPlaylist(list);
    expect(sent).toHaveLength(PLAYLIST_FILE_MAX);
    expect(sent[0]).toBe("s0");
    expect(cut).toBe(50);
  });
});

// Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
describe("left out note", () => {
  it("says how many songs are in the file when the server left some out, and nothing otherwise", () => {
    expect(leftOutNote(1, 2)).toBe("1 of 2 songs are in the file; the rest were left out.");
    expect(leftOutNote(2, 2)).toBeUndefined();
  });
});
