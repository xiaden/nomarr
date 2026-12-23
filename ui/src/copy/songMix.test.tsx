import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { SONG_MIX_SAVE, SONG_MIX_SEASONAL } from "./playlists";

afterEach(cleanup);

const text = (node: React.ReactNode) => render(<div>{node}</div>).container.textContent ?? "";

describe("song path and song alchemy copy", () => {
  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  it("says seasonal songs are allowed when the start, end or an added song is itself seasonal", () => {
    const seasonal = text(SONG_MIX_SEASONAL);
    expect(seasonal).toMatch(/start or end song of a path, or a song you add to a mix/);
    expect(seasonal).toMatch(/A song you subtract does not count/);
  });

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  it("does not promise a Navidrome plugin feature that does not exist", () => {
    expect(text(SONG_MIX_SAVE)).not.toMatch(/plugin/i);
  });
});
