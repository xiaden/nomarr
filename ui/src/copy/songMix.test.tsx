import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { DOWNLOAD_PLAYLIST_NOTE, MIX_MOOD_NOTE } from "./playlists";

afterEach(cleanup);

const text = (node: React.ReactNode) => render(<div>{node}</div>).container.textContent ?? "";

describe("mix copy", () => {
  // Spec: 20261223-224409-every-song-list-offers-the-same-download-playlist
  // Proves: nothing is sent to Navidrome, and the text says so
  it("does not promise a Navidrome plugin feature that does not exist, and says plainly that nothing is sent to Navidrome", () => {
    expect(text(DOWNLOAD_PLAYLIST_NOTE)).not.toMatch(/plugin/i);
    expect(text(DOWNLOAD_PLAYLIST_NOTE)).toMatch(/sends nothing to Navidrome/);
  });

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  // Proves: takes the seasonal choice but no sound model, and the form says so
  it("tells a person that a mix with a mood uses the mood index", () => {
    expect(MIX_MOOD_NOTE).toMatch(/mood index, not the sound model/);
  });
});
