/** Words for the optional Lidarr connection. Shown only in Settings, and in Curate once the connection is on. */
import type { ReactNode } from "react";

export const LIDARR_TITLE = "Lidarr (optional)";

export const LIDARR_INTRO: ReactNode = (
  <>
    Connect Lidarr and Nomarr tells it about files it converts, so Lidarr doesn&rsquo;t find them missing and search
    again, and Curate&rsquo;s Re-acquire list can ask it for a better copy. It stays off until you turn it on here.
  </>
);

export const LIDARR_HOW: ReactNode = (
  <>
    After a conversion, Nomarr asks Lidarr to rescan the folders it changed; if Lidarr is away, the folders wait and are
    tried again, and the conversion never waits for it. Sending an album to Lidarr puts it in line; Nomarr searches the
    album, picks a lossless release and tells Lidarr to download it. An album is the folder its files lie in, and
    sending it covers every flagged song in it. Nomarr never changes Lidarr&rsquo;s quality profiles. A song leaves the
    Re-acquire list when its replaced file is scanned, or when you dismiss it or its album. Songs are matched to Lidarr
    by file path: Nomarr looks for each file under Lidarr&rsquo;s root folders, or through the path mapping if you set
    one.
  </>
);

export const LIDARR_KEY_HELP = "From Lidarr's Settings, General, API key. Stored on the server and never shown again.";

export const SEND_LABEL = "Send to Lidarr";

export const SEND_ALL_LABEL = "Send all to Lidarr";

/** Outcome text per request state, as shown on the Re-acquire row. */
export const OUTCOME_LABEL: Record<string, string> = {
  next: "Next in line",
  in_line: "In line",
  scanned: "In line",
  searching: "Searching Lidarr…",
  grabbed: "Lidarr is downloading",
  queued: "Lidarr is already downloading the album",
  arrived: "New files are here. Scan the library to take them in",
  dropped: "Lidarr no longer has the download, and your files are unchanged",
  no_lossless: "No lossless release to download",
  other_edition: "Only other editions of the album found, so nothing was downloaded",
  not_in_lidarr: "Not in your Lidarr library, so nothing was searched",
  artist_added: "Artist added to Lidarr",
  matched: "Matched in Lidarr",
  changed: "Files have changed since the last scan, so nothing was sent. Scan the library first",
  failed: "Could not send",
};

/** What the albums already dealt with came to, in the order shown on the line's card. */
export const OUTCOME_COUNTS: [outcome: string, label: string][] = [
  ["grabbed", "sent to download"],
  ["queued", "already downloading"],
  ["arrived", "arrived; scan the library to take them in"],
  ["dropped", "dropped by Lidarr before they arrived"],
  ["artist_added", "waiting for Lidarr to scan a new artist"],
  ["matched", "waiting for Lidarr to take in their match"],
  ["changed", "changed since the last scan"],
  ["no_lossless", "without a lossless release"],
  ["other_edition", "found only as another edition"],
  ["not_in_lidarr", "not in Lidarr"],
  ["failed", "could not be sent"],
];

export const LINE_TITLE = "Sent to Lidarr";

export const SEND_ALL_BODY =
  "Lidarr downloads whole albums, so songs of those albums flagged for another reason go with them. Nomarr sends the albums in the background, one at a time, and waits whenever Lidarr has enough to download, so a long list can take days. You can stop the line at any time.";
