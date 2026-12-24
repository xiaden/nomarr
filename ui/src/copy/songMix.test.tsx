import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { DOWNLOAD_PLAYLIST_NOTE, MIX_MOOD_NOTE, SONG_MIX_SEASONAL } from "./playlists";

afterEach(cleanup);

const text = (node: React.ReactNode) => render(<div>{node}</div>).container.textContent ?? "";

describe("mix copy", () => {
  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  it("says seasonal songs are allowed when the start, end or an added song is itself seasonal", () => {
    const seasonal = text(SONG_MIX_SEASONAL);
    expect(seasonal).toMatch(/start or end song of a path, or a song you add to a mix/);
    expect(seasonal).toMatch(/A song you subtract does not count/);
  });

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  it("does not promise a Navidrome plugin feature that does not exist, and says plainly that nothing is sent to Navidrome", () => {
    expect(text(DOWNLOAD_PLAYLIST_NOTE)).not.toMatch(/plugin/i);
    expect(text(DOWNLOAD_PLAYLIST_NOTE)).toMatch(/sends nothing to Navidrome/);
  });

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  it("tells a person that a mix with a mood uses the mood index", () => {
    expect(MIX_MOOD_NOTE).toMatch(/mood index, not the sound model/);
  });
});
