import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Reacquire } from "./Reacquire";

const song = (id: string, title: string) => ({
  file_id: id,
  title,
  artist: "Abba",
  album: "",
  path: "",
  source: "mp3 128k",
  outcome: null as string | null,
  detail: null as string | null,
});

const album = (id: string, name: string, songs: ReturnType<typeof song>[], folderKey = `lib:${name}`) => ({
  album_id: id,
  folder_key: folderKey,
  name,
  artist: "Abba",
  songs: songs.map((s) => ({ ...s, album: name, path: `/music/Abba/${name}/${s.title}.opus` })),
});

const ARRIVAL = [song("a", "Dancing Queen"), song("b", "Knowing Me")];
const GOLD = song("c", "Money");

const state = {
  leftOut: 0,
  albums: [] as ReturnType<typeof album>[],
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
let reason = "mp3 under 224k";
const sent: unknown[] = [];
const dismissed: { path: string; body: unknown }[] = [];
const stops: string[] = [];
const searches: string[] = [];
const later: { albums: ReturnType<typeof album>[] } = { albums: [] };

const group = (albums: ReturnType<typeof album>[], totals?: Partial<Record<string, number>>) => ({
  reason,
  total_albums: albums.length,
  total_songs: albums.reduce((n, a) => n + a.songs.length, 0),
  sendable_albums: albums.length,
  sendable_songs: albums.reduce((n, a) => n + a.songs.length, 0),
  albums,
  ...totals,
});

vi.mock("@/ui/PlayButton", () => ({ PlayButton: () => null }));
vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string, init?: { params?: { query?: { search?: string; offset?: number } } }) => {
      if (path === "/api/web/lidarr/status") return { data: state.status };
      if (path === "/api/web/lidarr/line") return { data: state.line };
      if (path === "/api/web/format-conversion/reacquire") {
        const search = init?.params?.query?.search ?? "";
        searches.push(search);
        if (init?.params?.query?.offset) return { data: { groups: [group(later.albums)] } };
        if (search === "nobody") return { data: { groups: [] } };
        if (search === "money") return { data: { groups: [group([album("al-gold", "Gold", [GOLD])])] } };
        return {
          data: {
            groups: [group(state.albums, { total_albums: 700, total_songs: 2100, sendable_albums: 690 })],
            left_out_songs: state.leftOut,
          },
        };
      }
      return { data: {} };
    },
    POST: async (path: string, init: { body: unknown }) => {
      if (path.startsWith("/api/web/lidarr/reacquire")) sent.push(init.body);
      if (path.startsWith("/api/web/format-conversion/reacquire/dismiss")) dismissed.push({ path, body: init.body });
      if (path === "/api/web/lidarr/line/stop") stops.push(path);
      return { data: { albums: 1, songs: 2, changed_songs: 1 } };
    },
  },
  unwrap: (result: { data: unknown }) => result.data,
}));

function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <MemoryRouter>
      <QueryClientProvider client={client}>
        <Reacquire />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  state.status = { enabled: false, configured: false, queued_folders: 0, last_error: null };
  state.line = NOTHING_SENT;
  state.leftOut = 0;
  state.albums = [album("al-arrival", "Arrival", ARRIVAL), album("al-gold", "Gold", [GOLD])];
  stops.length = 0;
  sent.length = 0;
  dismissed.length = 0;
  searches.length = 0;
  later.albums = [];
  reason = "mp3 under 224k";
});
afterEach(cleanup);

const lidarrOn = () => {
  state.status = { ...state.status, enabled: true, configured: true };
};

describe("Curate Re-acquire by album", () => {
  // Spec: 20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with
  // Proves: Curate's re-acquire list shows the flagged songs by album
  it("shows one row per album with its song count, the songs closed until opened, and a single song in its row", async () => {
    mount();
    await screen.findByText("Arrival");
    expect(screen.getByText("Abba · 2 songs")).toBeTruthy();
    expect(screen.getByText("700 albums, 2,100 songs")).toBeTruthy();
    expect(screen.queryByText("Dancing Queen")).toBeNull();

    // A single flagged song shows its title in the row and has nothing to open.
    expect(screen.getByText("Money")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /songs of Gold/ })).toBeNull();

    const opener = screen.getByRole("button", { name: "Show the songs of Arrival" });
    expect(opener.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(opener);
    expect(opener.getAttribute("aria-expanded")).toBe("true");
    const songs = within(document.getElementById(opener.getAttribute("aria-controls")!)!);
    expect(songs.getByText("Dancing Queen")).toBeTruthy();
    expect(songs.getAllByText("mp3 128k")).toHaveLength(2);
    expect(songs.getByRole("button", { name: "Dismiss Knowing Me" })).toBeTruthy();
  });

  // Spec: 20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with
  // Proves: A song that lies directly in the library's folder is an album of its own.
  it("shows every song that lies directly in the library's folder, each with its actions", async () => {
    lidarrOn();
    const root = (id: string, title: string) => {
      const made = album(id, "", [song(id, title)], `lib:${title}.opus`);
      return { ...made, songs: made.songs.map((s) => ({ ...s, path: `/music/${title}.opus` })) };
    };
    state.albums = [root("r1", "One"), root("r2", "Two"), root("r3", "Three")];
    mount();
    for (const title of ["One", "Two", "Three"]) {
      await screen.findByText(title);
      expect(screen.getByRole("button", { name: `Dismiss ${title}` })).toBeTruthy();
      expect(screen.getByRole("button", { name: `Send to Lidarr: ${title}` })).toBeTruthy();
    }
    expect(screen.getAllByRole("button", { name: /^Dismiss / })).toHaveLength(3);
  });

  // Spec: 20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with
  // Proves: Curate's re-acquire list shows the flagged songs by album
  it("shows an album once when two pages hold it, also after its first song was dismissed in between", async () => {
    state.albums = [album("al-arrival", "Arrival", ARRIVAL), album("al-gold", "Gold", [GOLD])];
    // Gold's first song went; its id now names the next song, its folder key is the same.
    later.albums = [
      album("al-gold-2", "Gold", [song("d", "Voulez-Vous")]),
      album("al-abba", "Abba", [song("e", "SOS")]),
    ];
    mount();
    await screen.findByText("Arrival");
    fireEvent.click(await screen.findByRole("button", { name: /Show \d+ more album/ }));
    await screen.findByText("SOS");
    expect(screen.getAllByText("Money")).toHaveLength(1);
    expect(screen.queryByText("Voulez-Vous")).toBeNull();
    expect(screen.getAllByRole("button", { name: /^Dismiss / })).toHaveLength(3);
  });

  // Spec: 20261225-230703-the-re-acquire-list-shows-what-came-of-each-sent-album-and-when-a-song-l
  // Proves: when it is dismissed, alone or with its album
  it("dismisses a song alone or the whole album", async () => {
    mount();
    fireEvent.click(await screen.findByRole("button", { name: "Dismiss Arrival" }));
    await waitFor(() =>
      expect(dismissed).toEqual([
        { path: "/api/web/format-conversion/reacquire/dismiss-album", body: { album_id: "al-arrival" } },
      ]),
    );
    dismissed.length = 0;

    fireEvent.click(screen.getByRole("button", { name: "Show the songs of Arrival" }));
    fireEvent.click(screen.getByRole("button", { name: "Dismiss Knowing Me" }));
    await waitFor(() =>
      expect(dismissed).toEqual([{ path: "/api/web/format-conversion/reacquire/dismiss", body: { song_id: "b" } }]),
    );
  });

  // Spec: 20261230-005335-an-empty-audio-file-is-on-the-re-acquire-list-from-the-moment-a-scan-see
  // Proves: there is nothing to keep, so it cannot be dismissed
  it("offers no Dismiss for empty files, alone or by album", async () => {
    reason = "empty file";
    mount();
    fireEvent.click(await screen.findByRole("button", { name: "Show the songs of Arrival" }));
    expect(screen.getByText("Dancing Queen")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Dismiss/ })).toBeNull();
  });

  // Spec: 20261224-131634-lidarr-is-an-optional-connection-that-is-off-until-the-user-turns-it-on
  // Proves: With the connection off Nomarr opens no connection to Lidarr, queues nothing for it, and the UI mentions Lidarr only on the Settings card where it is turned on.
  it("says nothing about Lidarr while the connection is off or incomplete, and still groups by album", async () => {
    for (const status of [
      { enabled: false, configured: false },
      { enabled: true, configured: false },
    ]) {
      state.status = { ...state.status, ...status };
      const view = mount();
      await screen.findByText("Arrival");
      await new Promise((resolve) => setTimeout(resolve, 20));
      expect(document.body.textContent ?? "").not.toMatch(/lidarr/i);
      expect(screen.getAllByRole("button", { name: /Dismiss/ })).toHaveLength(2);
      view.unmount();
    }
  });
});

describe("Sending albums to Lidarr", () => {
  beforeEach(lidarrOn);

  // Spec: 20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with
  // Proves: an album is sent to Lidarr to fetch a better copy, one album or a whole list at a time
  it("sends an album by the id the list gave it", async () => {
    mount();
    fireEvent.click(await screen.findByRole("button", { name: "Send to Lidarr: Arrival" }));
    await waitFor(() => expect(sent).toEqual([{ album_ids: ["al-arrival"] }]));
  });

  // Spec: 20261225-230703-the-re-acquire-list-shows-what-came-of-each-sent-album-and-when-a-song-l
  // Proves: The list shows which albums were already sent and what came of them.
  it("shows what became of an album once, and offers another try only where it did not work", async () => {
    state.albums = [
      album("al-arrival", "Arrival", [
        { ...ARRIVAL[0], outcome: "in_line" }, // read before the line got to it
        { ...ARRIVAL[1], outcome: "no_lossless", detail: "4 releases found, none lossless" },
      ]),
      album("al-gold", "Gold", [{ ...GOLD, outcome: "no_lossless", detail: "4 releases found, none lossless" }]),
    ];
    state.line = {
      ...NOTHING_SENT,
      recent: [{ song_id: "a", outcome: "grabbed", detail: "Abba - Arrival [FLAC]", requested_at: 1 }],
    };
    mount();
    // Arrival: one song was grabbed (newer than the list), the other failed: the failure is what matters.
    await screen.findByText(/No lossless release to download: 4 releases/);
    await waitFor(() => expect(screen.getAllByText(/No lossless release to download/)).toHaveLength(2));
    expect(screen.queryByText(/Lidarr is downloading/)).toBeNull();
    expect(screen.getByRole("button", { name: "Send to Lidarr: Arrival" }).textContent).toContain("Try again");
    expect(screen.getByRole("button", { name: "Send to Lidarr: Money" }).textContent).toContain("Try again");
  });

  // Spec: 20261225-230703-the-re-acquire-list-shows-what-came-of-each-sent-album-and-when-a-song-l
  // Proves: The list shows which albums were already sent and what came of them.
  it("shows the download and offers no second send while Lidarr has the album", async () => {
    state.albums = [album("al-arrival", "Arrival", ARRIVAL)];
    state.line = {
      ...NOTHING_SENT,
      recent: [
        { song_id: "a", outcome: "grabbed", detail: "Abba - Arrival [FLAC]", requested_at: 1 },
        { song_id: "b", outcome: "grabbed", detail: "Abba - Arrival [FLAC]", requested_at: 1 },
      ],
    };
    mount();
    await screen.findByText(/Lidarr is downloading: Abba - Arrival \[FLAC\]/);
    expect(screen.queryByRole("button", { name: "Send to Lidarr: Arrival" })).toBeNull();
  });

  // Spec: 20261225-230703-the-re-acquire-list-shows-what-came-of-each-sent-album-and-when-a-song-l
  // Proves: The list shows which albums were already sent and what came of them.
  it("says when Lidarr lost a download, and offers another try", async () => {
    state.albums = [album("al-gold", "Gold", [{ ...GOLD, outcome: "dropped", detail: null }])];
    mount();
    await screen.findByText("Lidarr no longer has the download, and your files are unchanged");
    expect(screen.getByRole("button", { name: "Send to Lidarr: Money" }).textContent).toContain("Try again");
  });

  // Spec: 20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with
  // Proves: one album or a whole list at a time
  it("sends the whole reason after a confirmation, not only the albums on the page", async () => {
    mount();
    fireEvent.click(await screen.findByRole("button", { name: "Send all to Lidarr" }));
    expect(sent).toEqual([]);
    await screen.findByText("Send 690 albums to Lidarr?");
    fireEvent.click(screen.getByRole("button", { name: "Send all" }));
    await waitFor(() => expect(sent).toEqual([{ reason: "mp3 under 224k", search: "" }]));
  });

  // Spec: 20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-
  // Proves: The line survives a restart and is worked off one album folder at a time, songs sent by hand first.
  it("shows what waits, what is worked on and what came of the rest, and stops on request", async () => {
    state.line = {
      ...NOTHING_SENT,
      waiting_songs: 1599,
      waiting_albums: 310,
      current: "Abba/Arrival",
      counts: { in_line: 1599, searching: 11, grabbed: 120, arrived: 1, no_lossless: 8 },
    };
    mount();
    await screen.findByText("1,599 songs in 310 albums still waiting.");
    expect(screen.getByText("Working on Abba/Arrival")).toBeTruthy();
    expect(screen.getByText("sent to download").textContent).toBe("120 albums sent to download");
    screen.getByText("arrived; scan the library to take them in", { exact: false });
    expect(screen.getByText("without a lossless release").textContent).toBe("8 albums without a lossless release");
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    await waitFor(() => expect(stops).toHaveLength(1));
  });

  // Spec: 20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-
  // Proves: It stands still, with the reason shown, while the connection is off or unusable, Lidarr has too many albums in its download queue, or its indexers are paused.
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

describe("Searching the re-acquire list", () => {
  // Spec: 20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with
  // Proves: Lidarr downloads whole albums, so Curate's re-acquire list shows the flagged songs by album
  it("asks for the albums that match, sends only those, and says when none do", async () => {
    lidarrOn();
    mount();
    await screen.findByText("Arrival");
    const box = screen.getByRole("searchbox", { name: "Search the songs to re-acquire" });

    fireEvent.change(box, { target: { value: " money " } });
    await waitFor(() => expect(screen.queryByText("Arrival")).toBeNull());
    expect(searches.at(-1)).toBe("money");
    fireEvent.click(await screen.findByRole("button", { name: "Send all to Lidarr" }));
    fireEvent.click(await screen.findByRole("button", { name: "Send all" }));
    await waitFor(() => expect(sent).toEqual([{ reason: "mp3 under 224k", search: "money" }]));

    fireEvent.change(box, { target: { value: "nobody" } });
    await screen.findByText('No flagged song matches "nobody".');
  });
});

describe("Curate Re-acquire page, songs left out", () => {
  // Spec: 20261226-060350-the-re-acquire-page-says-how-many-songs-it-leaves-out
  // Proves: The page gives the number of songs that have no better copy.
  it("says how many songs are left out, with a pointer to the switch, and says nothing at zero", async () => {
    state.leftOut = 3;
    mount();
    const line = await screen.findByText(/3 songs are left out: Lidarr.s lossless copy was no better\./);
    expect(line).toBeTruthy();
    expect(screen.getByRole("link", { name: /Formats/ }).getAttribute("href")).toBe("/?tab=formats");

    cleanup();
    state.leftOut = 0;
    mount();
    await screen.findByText("Arrival");
    expect(screen.queryByText(/left out/)).toBeNull();
  });
});
