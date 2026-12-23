import type { Song } from "@/lib/songs";

/** The MusicBrainz identifiers a file carries, as tag key, label and musicbrainz.org path. Same keys the backend reads. */
export const MB_IDS = [
  { key: "musicbrainz_recordingid", label: "Recording", path: "recording" },
  { key: "musicbrainz_artistid", label: "Artist", path: "artist" },
  { key: "musicbrainz_albumid", label: "Release", path: "release" },
  { key: "musicbrainz_releasegroupid", label: "Release group", path: "release-group" },
  { key: "musicbrainz_workid", label: "Work", path: "work" },
] as const;

export type MusicBrainzLink = { label: string; id: string; url: string };

/** Every MusicBrainz identifier on the song, with its page on musicbrainz.org. */
export function musicBrainzLinks(song: Pick<Song, "tags">): MusicBrainzLink[] {
  const links: MusicBrainzLink[] = [];
  for (const { key, label, path } of MB_IDS) {
    const seen = new Set<string>();
    for (const tag of song.tags) {
      if (tag.key !== key || seen.has(tag.value)) continue;
      seen.add(tag.value);
      links.push({ label, id: tag.value, url: `https://musicbrainz.org/${path}/${encodeURIComponent(tag.value)}` });
    }
  }
  return links;
}
