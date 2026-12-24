import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Reacquire } from "./Formats";

const state = {
  songs: [] as unknown[],
  status: { enabled: false, configured: false, queued_folders: 0, last_error: null as string | null },
  line: {
    waiting_songs: 0,
    waiting_albums: 0,
    current: null as string | null,
    held: null as string | null,
    counts: {} as Record<string, number>,
    recent: [] as { song_id: string; outcome: string; detail: string | null; requested_at: number }[],
  },
};
const NOTHING_SENT = state.line;
const sent: unknown[] = [];
const stops: string[] = [];
const searches: string[] = [];

const song = (id: string, title: string) => ({
  file_id: id,
  title,
  artist: "Abba",
  album: "Arrival",
  path: `/music/Abba/${title}.opus`,
  source: "mp3 128k",
  outcome: null as string | null,
  detail: null as string | null,
});

const SONGS = [song("a", "Dancing Queen"), song("b", "Money")];

vi.mock("@/ui/PlayButton", () => ({ PlayButton: () => null }));
vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string, init?: { params?: { query?: { search?: string } } }) => {
      if (path === "/api/web/lidarr/status") return { data: state.status };
      if (path === "/api/web/lidarr/line") return { data: state.line };
      if (path === "/api/web/format-conversion/reacquire") {
        const search = init?.params?.query?.search ?? "";
        searches.push(search);
        if (search === "nobody") return { data: { groups: [] } };
        if (search === "money")
          return {
            data: { groups: [{ reason: "mp3 under 224k", total: 1, sendable: 1, songs: [song("b", "Money")] }] },
          };
        return {
          data: {
            groups: [{ reason: "mp3 under 224k", total: 700, sendable: 690, songs: state.songs }],
          },
        };
      }
      return { data: {} };
    },
    POST: async (path: string, init: { body: unknown }) => {
      if (path.startsWith("/api/web/lidarr/reacquire")) sent.push(init.body);
      if (path === "/api/web/lidarr/line/stop") stops.push(path);
      return { data: { accepted: 1 } };
    },
  },
  unwrap: (result: { data: unknown }) => result.data,
}));

function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <Reacquire />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  state.status = { enabled: false, configured: false, queued_folders: 0, last_error: null };
  state.line = NOTHING_SENT;
  state.songs = SONGS;
  stops.length = 0;
  sent.length = 0;
  searches.length = 0;
});
afterEach(cleanup);

// Spec: 20261223-055551-with-the-lidarr-connection-off-nothing-in-the-ui-mentions-lidarr-except- the
// connection is optional and off by default; "with it off, nothing in the UI mentions Lidarr except the
// Settings card".
// Spec: 20261223-055551-with-the-lidarr-connection-off-nothing-in-the-ui-mentions-lidarr-except-
describe("Curate Re-acquire and the optional Lidarr connection", () => {
  it("says nothing about Lidarr while the connection is off or incomplete", async () => {
    for (const status of [
      { enabled: false, configured: false },
      { enabled: true, configured: false },
    ]) {
      state.status = { ...state.status, ...status };
      const view = mount();
      await screen.findByText("Dancing Queen", { exact: false });
      await new Promise((resolve) => setTimeout(resolve, 20));
      expect(document.body.textContent ?? "").not.toMatch(/lidarr/i);
      expect(screen.getAllByRole("button", { name: /Dismiss/ })).toHaveLength(2);
      view.unmount();
    }
  });

  it("offers Send to Lidarr per song once the connection is on", async () => {
    state.status = { ...state.status, enabled: true, configured: true };
    mount();
    fireEvent.click(await screen.findByRole("button", { name: "Send to Lidarr: Dancing Queen" }));
    await waitFor(() => expect(sent).toEqual([{ song_ids: ["a"] }]));
  });

  it("shows what became of each sent song, and offers another try only where it did not work", async () => {
    state.status = { ...state.status, enabled: true, configured: true };
    state.songs = [
      { ...SONGS[0], outcome: "in_line" }, // read before the line got to it
      { ...SONGS[1], outcome: "no_lossless", detail: "4 releases found, none lossless" },
    ];
    state.line = {
      ...NOTHING_SENT,
      recent: [{ song_id: "a", outcome: "grabbed", detail: "Abba - Arrival [FLAC]", requested_at: 1 }],
    };
    mount();
    await screen.findByText(/Lidarr is downloading: Abba - Arrival \[FLAC\]/);
    expect(screen.getByText(/No lossless release to download: 4 releases/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Send to Lidarr: Dancing Queen" })).toBeNull();
    expect(screen.getByRole("button", { name: "Send to Lidarr: Money" }).textContent).toContain("Try again");
  });

  it("says when Lidarr lost a download, and offers another try", async () => {
    state.status = { ...state.status, enabled: true, configured: true };
    state.songs = [{ ...SONGS[0], outcome: "dropped", detail: null }];
    mount();
    await screen.findByText("Lidarr no longer has the download, and your file is unchanged");
    expect(screen.getByRole("button", { name: "Send to Lidarr: Dancing Queen" }).textContent).toContain("Try again");
  });

  it("says when Lidarr only found other editions of the album, and offers another try", async () => {
    state.status = { ...state.status, enabled: true, configured: true };
    state.songs = [
      { ...SONGS[0], outcome: "other_edition", detail: "1 lossless release found, but not of Arrival deluxe" },
    ];
    mount();
    await screen.findByText(/Only other editions of the album found, so nothing was downloaded: 1 lossless release/);
    expect(screen.getByRole("button", { name: "Send to Lidarr: Dancing Queen" }).textContent).toContain("Try again");
  });
});

// Spec: 20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album- beside
// 21,556 songs: "I'd suggest an add all as well, with proper queue, status, and updating."
// Spec: 20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-
describe("Sending a whole re-acquire list to Lidarr", () => {
  beforeEach(() => {
    state.status = { ...state.status, enabled: true, configured: true };
  });

  it("sends the whole reason after a confirmation, not only the songs on the page", async () => {
    mount();
    fireEvent.click(await screen.findByRole("button", { name: "Send to Lidarr: all 690" }));
    expect(sent).toEqual([]);
    await screen.findByText("Send 690 songs to Lidarr?");
    fireEvent.click(screen.getByRole("button", { name: "Send all" }));
    await waitFor(() => expect(sent).toEqual([{ reason: "mp3 under 224k", search: "" }]));
  });

  it("says nothing about the line until something was sent", async () => {
    mount();
    await screen.findByRole("button", { name: "Send to Lidarr: all 690" });
    expect(screen.queryByText("Sent to Lidarr")).toBeNull();
  });

  it("shows what waits, what is worked on and what came of the rest, and stops on request", async () => {
    state.line = {
      ...NOTHING_SENT,
      waiting_songs: 1599,
      waiting_albums: 310,
      current: "Abba/Arrival",
      counts: { in_line: 1599, searching: 11, grabbed: 120, no_lossless: 8 },
    };
    mount();
    await screen.findByText("1,599 songs in 310 albums still waiting.");
    expect(screen.getByText("Working on Abba/Arrival")).toBeTruthy();
    expect(screen.getByText("sent to download").textContent).toBe("120 sent to download");
    expect(screen.getByText("without a lossless release").textContent).toBe("8 without a lossless release");
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    await waitFor(() => expect(stops).toHaveLength(1));
  });

  it("says why the line stands still", async () => {
    state.line = {
      ...NOTHING_SENT,
      waiting_songs: 3,
      waiting_albums: 1,
      held: "Lidarr already has 43 albums to download",
    };
    mount();
    await screen.findByText("On hold: Lidarr already has 43 albums to download. Nomarr tries again every minute.");
  });
});

// Spec: 20261223-050026-every-song-flagged-for-re-acquiring-can-be-reached-by-paging-its-reason-
describe("Searching the re-acquire list", () => {
  it("asks for the songs that match, sends only those, and says when none do", async () => {
    state.status = { ...state.status, enabled: true, configured: true };
    mount();
    await screen.findByText("Dancing Queen", { exact: false });
    const box = screen.getByRole("searchbox", { name: "Search the songs to re-acquire" });

    fireEvent.change(box, { target: { value: " money " } });
    await waitFor(() => expect(screen.queryByText("Dancing Queen", { exact: false })).toBeNull());
    expect(searches.at(-1)).toBe("money");
    fireEvent.click(await screen.findByRole("button", { name: "Send to Lidarr: all 1" }));
    fireEvent.click(await screen.findByRole("button", { name: "Send all" }));
    await waitFor(() => expect(sent).toEqual([{ reason: "mp3 under 224k", search: "money" }]));

    fireEvent.change(box, { target: { value: "nobody" } });
    await screen.findByText('No flagged song matches "nobody".');
  });
});
