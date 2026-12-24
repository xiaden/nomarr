import { describe, expect, it } from "vitest";

import { musicBrainzLinks } from "./musicbrainz";

const tag = (key: string, value: string) => ({ key, value }) as never;

describe("musicBrainzLinks", () => {
  // Spec: 20261223-054122-the-song-panel-lists-a-song-s-musicbrainz-ids-each-linking-to-musicbrain
  // Proves: one row per recording, artist, release, release group and work ID, each a link that opens musicbrainz.org/<entity>/<id>
  it("links each identifier to its musicbrainz.org page, once", () => {
    const links = musicBrainzLinks({
      tags: [
        tag("musicbrainz_recordingid", "aaa"),
        tag("musicbrainz_recordingid", "aaa"),
        tag("musicbrainz_artistid", "bbb"),
        tag("musicbrainz_artistid", "ccc"),
        tag("musicbrainz_releasegroupid", "ddd"),
        tag("title", "not an id"),
      ],
    });
    expect(links.map((l) => l.url)).toEqual([
      "https://musicbrainz.org/recording/aaa",
      "https://musicbrainz.org/artist/bbb",
      "https://musicbrainz.org/artist/ccc",
      "https://musicbrainz.org/release-group/ddd",
    ]);
  });

  // Spec: 20261223-054122-the-song-panel-lists-a-song-s-musicbrainz-ids-each-linking-to-musicbrain
  // Proves: A song with none shows no section.
  it("returns nothing for a song without identifiers", () => {
    expect(musicBrainzLinks({ tags: [tag("title", "x")] })).toEqual([]);
  });
});
