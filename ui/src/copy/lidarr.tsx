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
    tried again, and the conversion never waits for it. Sending a song to Lidarr searches its whole album, picks a
    lossless release and tells Lidarr to download it. Nomarr never changes Lidarr&rsquo;s quality profiles. The song
    leaves the Re-acquire list when its replaced file is scanned, or when you dismiss it. Songs are matched to Lidarr by
    file path: Nomarr looks for each file under Lidarr&rsquo;s root folders, or through the path mapping if you set one.
  </>
);

export const LIDARR_KEY_HELP = "From Lidarr's Settings, General, API key. Stored on the server and never shown again.";

export const SEND_LABEL = "Send to Lidarr";

/** Outcome text per request state, as shown on the Re-acquire row. */
export const OUTCOME_LABEL: Record<string, string> = {
  searching: "Searching Lidarr…",
  grabbed: "Lidarr is downloading",
  queued: "Lidarr is already downloading it",
  no_lossless: "No lossless release found",
  not_in_lidarr: "Not found in Lidarr",
  failed: "Could not send",
};
