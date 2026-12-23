import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PreferencesProvider } from "@/lib/preferences";

import { TextSearch } from "./TextSearch";

const calls: Array<{ path: string; body?: Record<string, unknown> }> = [];
const downloads: Array<{ name: string; text: string }> = [];
let status: Record<string, unknown>;
let statusReads = 0;
let failing: string | null = null;
const prefs = { mode: "simple", seen_intros: [] as string[], open_layers: [] as string[] };

vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string) => {
      if (path === "/api/web/text-search/status") {
        statusReads += 1;
        return { data: status };
      }
      return { data: { ...prefs } };
    },
    PATCH: async (_path: string, init: { body: Record<string, unknown> }) => {
      Object.assign(prefs, init.body);
      return { data: { ...prefs } };
    },
    POST: async (path: string, init: { body?: Record<string, unknown> } = {}) => {
      calls.push({ path, body: init.body });
      if (failing && path.includes("/backfill")) throw new Error(failing);
      if (path === "/api/web/text-search") {
        return {
          data: {
            songs: [
              { file_id: "a1", title: "Blue Rain", artist: "Trio", album: "Late", score: 0.61 },
              { file_id: "a2", title: "Slow Neon", artist: "Duo", album: "Night", score: 0.42 },
            ],
          },
        };
      }
      return { data: { playlist_name: "rainy jazz", m3u_content: "#EXTM3U", track_count: 2, missing_ids: [] } };
    },
  },
  unwrap: (result: { data: unknown }) => result.data,
}));
vi.mock("@/lib/playlists", () => ({
  download: (name: string, text: string) => downloads.push({ name, text }),
}));
vi.mock("@/ui/PlayButton", () => ({ PlayButton: () => null }));

function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <PreferencesProvider>
        <TextSearch />
      </PreferencesProvider>
    </QueryClientProvider>,
  );
}

const ready = {
  installed: true,
  ready: true,
  missing: 0,
  with_vector: 10,
  unreadable: 0,
  build: {
    running: false,
    done: 0,
    total: 0,
    skipped: 0,
    error: null,
    gave_up: false,
    mode: "on",
    waiting_retry: false,
  },
};

beforeEach(() => {
  calls.length = 0;
  downloads.length = 0;
  statusReads = 0;
  failing = null;
  status = ready;
  Object.assign(prefs, { mode: "simple", seen_intros: [], open_layers: [] });
});
afterEach(cleanup);

describe("TextSearch", () => {
  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("searches one box, lists songs with scores, and makes a playlist from them", async () => {
    mount();
    const box = await screen.findByLabelText("Describe the music");
    fireEvent.change(box, { target: { value: "rainy late-night jazz" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));

    await waitFor(() => expect(screen.getByText("Blue Rain")).toBeTruthy());
    expect(screen.getByText("0.61")).toBeTruthy();
    expect(calls[0]).toEqual({
      path: "/api/web/text-search",
      body: { query: "rainy late-night jazz", limit: 50, mood: null },
    });

    fireEvent.click(screen.getByRole("button", { name: /Make a playlist from these/ }));
    await waitFor(() => expect(downloads).toHaveLength(1));
    expect(calls[1].body).toEqual({ file_ids: ["a1", "a2"], playlist_name: "rainy late-night jazz" });
    expect(downloads[0].name).toBe("rainy jazz.m3u");
  });

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("says what is happening instead of an empty list while the song vectors are being made", async () => {
    status = {
      ...ready,
      ready: false,
      missing: 40,
      build: { ...ready.build, running: true, done: 3, total: 40 },
    };
    mount();
    await waitFor(() => expect(screen.getByText(/Making the song vectors \(3 of 40\)/)).toBeTruthy());
    const search = screen.getByRole("button", { name: "Search" }) as HTMLButtonElement;
    expect(search.disabled).toBe(true);
  });

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("explains that the model is missing, and that the match can be wrong, in plain words", async () => {
    status = { installed: false, ready: false, missing: 0, unreadable: 0, with_vector: 0, build: ready.build };
    mount();
    await waitFor(() => expect(screen.getByText(/needs the vibe model/)).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: /How does it work/ }));
    await waitFor(() => expect(screen.getByText(/can be wrong/)).toBeTruthy());
  });

  async function searchFor(words: string) {
    const box = await screen.findByLabelText("Describe the music");
    fireEvent.change(box, { target: { value: words } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(screen.getByText("Blue Rain")).toBeTruthy());
    return box;
  }

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("names the playlist from the searched words, not from the text box now", async () => {
    mount();
    const box = await searchFor("rainy late-night jazz");
    fireEvent.change(box, { target: { value: "something else" } });
    fireEvent.click(screen.getByRole("button", { name: /Make a playlist from these/ }));
    await waitFor(() => expect(downloads).toHaveLength(1));
    expect(calls[1].body).toMatchObject({ playlist_name: "rainy late-night jazz" });
  });

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("keeps old results, says which search they belong to, and says Search updates them", async () => {
    prefs.mode = "expert";
    mount();
    const box = await searchFor("rainy late-night jazz");
    expect(screen.getByText("Results for “rainy late-night jazz”")).toBeTruthy();
    expect(screen.queryByText(/Press Search to update/)).toBeNull();
    fireEvent.change(box, { target: { value: "loud punk" } });
    expect(screen.getByText("Blue Rain")).toBeTruthy();
    expect(screen.getByText("Results for “rainy late-night jazz”")).toBeTruthy();
    expect(screen.getByText(/Press Search to update these results/)).toBeTruthy();
    fireEvent.change(box, { target: { value: "rainy late-night jazz" } });
    expect(screen.queryByText(/Press Search to update/)).toBeNull();
    fireEvent.change(screen.getByLabelText("How many songs"), { target: { value: "100" } });
    expect(screen.getByText(/Press Search to update these results/)).toBeTruthy();
  });

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("names the mood of the search and says when the mood left fewer songs than asked for", async () => {
    prefs.mode = "expert";
    mount();
    fireEvent.change(await screen.findByLabelText("Only songs with this mood"), { target: { value: "sad" } });
    await searchFor("slow piano");
    expect(screen.getByText("Results for “slow piano”, only sad songs")).toBeTruthy();
    expect(screen.getByText(/Only 2 songs came back, fewer than the 50 asked for/)).toBeTruthy();
  });

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("does not claim a shortfall without a mood", async () => {
    mount();
    await searchFor("slow piano");
    expect(screen.queryByText(/fewer than the/)).toBeNull();
  });

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("says the making of vectors was stopped, with the missing count, and offers Build", async () => {
    status = { ...ready, ready: false, missing: 40, with_vector: 0, build: { ...ready.build, mode: "stopped" } };
    prefs.mode = "expert";
    mount();
    await waitFor(() =>
      expect(screen.getAllByText(/The making of song vectors was stopped\. 40 songs/).length).toBeGreaterThan(0),
    );
    expect(screen.queryByText(/about to start/)).toBeNull();
    await waitFor(() => expect(screen.getAllByRole("button", { name: /^Build$/ }).length).toBe(2)); // the card and the panel
    expect(screen.queryByRole("button", { name: /Build it now|Rebuild/ })).toBeNull();
    expect(screen.getAllByText(/Build continues it/).length).toBe(2);
  });

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("says the vectors were stopped in the panel when some songs are ready", async () => {
    status = { ...ready, missing: 7, build: { ...ready.build, mode: "stopped" } };
    prefs.mode = "expert";
    mount();
    await waitFor(() => expect(screen.getByText(/7 songs are still missing\. Build continues it/)).toBeTruthy());
    expect(screen.queryByText(/updates by itself/)).toBeNull();
    expect(screen.getByRole("button", { name: /^Build$/ })).toBeTruthy();
  });

  const notReady = { ...ready, ready: false, missing: 0, with_vector: 0 };

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("says no song has been analysed, not that a start is near, when there is nothing to make", async () => {
    status = notReady;
    mount();
    await waitFor(() => expect(screen.getByText(/no song has been analysed/)).toBeTruthy());
    expect(screen.queryByText(/about to start/)).toBeNull();
  });

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("says a start is near only when songs wait for a vector and nothing has failed", async () => {
    status = { ...notReady, missing: 12 };
    mount();
    await waitFor(() => expect(screen.getByText(/about to start making the song vectors/)).toBeTruthy());
  });

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("shows the error and Try again on the card when the automatic runs gave up", async () => {
    status = { ...notReady, missing: 12, build: { ...ready.build, error: "disk full", gave_up: true } };
    mount();
    await waitFor(() => expect(screen.getByText(/Making the song vectors failed: disk full/)).toBeTruthy());
    expect(screen.queryByText(/about to start/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(calls.some((call) => call.path === "/api/web/text-search/backfill")).toBe(true));
  });

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("says a failed run retries by itself while it waits, with no Try again button", async () => {
    status = { ...notReady, missing: 12, build: { ...ready.build, error: "disk full", waiting_retry: true } };
    mount();
    await waitFor(() => expect(screen.getByText(/Nomarr tries again on its own/)).toBeTruthy());
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
  });

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("says unreadable songs wait for Build, not that they update by themselves", async () => {
    status = { ...ready, unreadable: 3 };
    prefs.mode = "expert";
    mount();
    await waitFor(() => expect(screen.getByText(/3 songs could not be read; Build tries them again/)).toBeTruthy());
    expect(screen.queryByText(/updates by itself|they update by itself/)).toBeNull();
  });

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("says songs still to make are made by Nomarr, with the plural grammar of song vectors", async () => {
    status = { ...ready, missing: 5 };
    prefs.mode = "expert";
    mount();
    await waitFor(() =>
      expect(screen.getByText(/5 songs have no vector yet; Nomarr makes them by itself/)).toBeTruthy(),
    );
  });

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("puts Build on the card when the only songs left are unreadable or the making was stopped", async () => {
    status = { ...notReady, unreadable: 3 };
    mount();
    await waitFor(() => expect(screen.getByText(/3 songs could not be read; Build tries them again/)).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Build" }));
    await waitFor(() => expect(calls.some((call) => call.path === "/api/web/text-search/backfill")).toBe(true));
    cleanup();
    calls.length = 0;
    status = { ...notReady, missing: 4, build: { ...ready.build, mode: "stopped" } };
    mount();
    await waitFor(() => expect(screen.getByText(/4 songs still have no vector\. Build continues it/)).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Build" }));
    await waitFor(() => expect(calls.some((call) => call.path === "/api/web/text-search/backfill")).toBe(true));
  });

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("does not print 0 songs after a Stop when nothing is left to make", async () => {
    status = { ...notReady, unreadable: 2, build: { ...ready.build, mode: "stopped" } };
    mount();
    await waitFor(() => expect(screen.getByText(/2 songs could not be read/)).toBeTruthy());
    expect(screen.queryByText(/0 songs/)).toBeNull();
  });

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("keeps reading the status slowly while ready songs still wait for a vector", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      prefs.mode = "expert";
      status = { ...ready, missing: 5 };
      mount();
      await waitFor(() => expect(screen.getByText(/5 songs have no vector yet/)).toBeTruthy());
      status = { ...ready };
      await vi.advanceTimersByTimeAsync(11_000);
      await waitFor(() => expect(screen.queryByText(/no vector yet/)).toBeNull());
    } finally {
      vi.useRealTimers();
    }
  });

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("keeps reading the status slowly while text search is installed but not ready", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      status = { ...notReady, missing: 12 };
      mount();
      await waitFor(() => expect(screen.getByText(/about to start/)).toBeTruthy());
      status = { ...ready };
      await vi.advanceTimersByTimeAsync(11_000);
      await waitFor(() => expect(screen.queryByText(/about to start/)).toBeNull());
    } finally {
      vi.useRealTimers();
    }
  });

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("does not say it gave up, or show the old error, when no song is missing any more", async () => {
    status = { ...ready, unreadable: 2, build: { ...ready.build, error: "disk full", gave_up: true } };
    prefs.mode = "expert";
    mount();
    await waitFor(() => expect(screen.getByText(/2 songs could not be read/)).toBeTruthy());
    expect(screen.queryByText(/disk full/)).toBeNull();
    expect(screen.queryByText(/gave up/)).toBeNull();
  });

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("keeps reading the status slowly while unreadable songs wait for their day", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      prefs.mode = "expert";
      status = { ...ready, unreadable: 3 };
      mount();
      await waitFor(() => expect(screen.getByText(/3 songs could not be read/)).toBeTruthy());
      status = { ...ready, missing: 3 };
      await vi.advanceTimersByTimeAsync(11_000);
      await waitFor(() => expect(screen.getByText(/3 songs have no vector yet/)).toBeTruthy());
    } finally {
      vi.useRealTimers();
    }
  });

  // Spec: 20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c
  it("says nothing starts by itself before a first Build, and Build is on the card", async () => {
    status = { ...ready, ready: false, with_vector: 0, missing: 40, build: { ...ready.build, mode: "not_started" } };
    mount();
    await waitFor(() => expect(screen.getByText(/40 songs are not prepared for this search yet/)).toBeTruthy());
    expect(screen.getByText(/Nomarr does not start this by itself/)).toBeTruthy();
    expect(screen.getByText(/long background work/)).toBeTruthy();
    expect(screen.queryByText(/about to start/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Build" }));
    await waitFor(() => expect(calls.some((call) => call.path === "/api/web/text-search/backfill")).toBe(true));
  });

  // Spec: 20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c
  it("counts unreadable songs in the total of the partial-coverage line", async () => {
    status = { ...ready, with_vector: 3, missing: 900, unreadable: 7, build: { ...ready.build, mode: "not_started" } };
    mount();
    await screen.findByText("Results cover only part of the library: 3 of 910 songs have a vector.");
  });

  // Spec: 20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c
  it("also says it on the card when a few new songs are searchable and most are not prepared", async () => {
    status = { ...ready, with_vector: 3, missing: 900, build: { ...ready.build, mode: "not_started" } };
    mount();
    await waitFor(() => expect(screen.getByText(/900 songs are not prepared for this search yet/)).toBeTruthy());
    expect(screen.getByText("Results cover only part of the library: 3 of 903 songs have a vector.")).toBeTruthy();
    expect(screen.queryByText(/only the songs that are prepared/)).toBeNull();
    expect(screen.getByRole("button", { name: "Build" })).toBeTruthy();
    expect((screen.getByRole("button", { name: "Search" }) as HTMLButtonElement).disabled).toBe(true);
  });

  // Spec: 20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c
  it("says nothing about the backfill before a first Build when no song is missing", async () => {
    status = { ...ready, build: { ...ready.build, mode: "not_started" } };
    mount();
    await screen.findByLabelText("Describe the music");
    expect(screen.queryByText(/not prepared/)).toBeNull();
  });

  // Spec: 20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c
  it("says a start is near and that Nomarr makes them itself only in mode on", async () => {
    status = { ...notReady, missing: 12 };
    mount();
    await waitFor(() => expect(screen.getByText(/about to start/)).toBeTruthy());
    expect(screen.queryByText(/not prepared/)).toBeNull();
  });

  // Spec: 20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c
  it("stops reading the status before a first Build, and follows the run after a Build in this page", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      status = { ...ready, ready: false, with_vector: 0, missing: 40, build: { ...ready.build, mode: "not_started" } };
      mount();
      await waitFor(() => expect(screen.getByText(/not prepared/)).toBeTruthy());
      await vi.advanceTimersByTimeAsync(35_000);
      expect(statusReads).toBe(1);
      status = {
        ...status,
        build: { ...ready.build, mode: "on", running: true, done: 1, total: 40 },
      };
      fireEvent.click(screen.getByRole("button", { name: "Build" }));
      await waitFor(() => expect(screen.getByText(/Making the song vectors \(1 of 40\)/)).toBeTruthy());
      const afterBuild = statusReads;
      await vi.advanceTimersByTimeAsync(2500);
      expect(statusReads).toBeGreaterThan(afterBuild);
    } finally {
      vi.useRealTimers();
    }
  });

  // Spec: 20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c
  it("keeps the stopped sentence for a stop while some songs are searchable, and not the not-started one", async () => {
    status = { ...ready, missing: 7, build: { ...ready.build, mode: "stopped" } };
    prefs.mode = "expert";
    mount();
    await waitFor(() => expect(screen.getByText(/7 songs are still missing\. Build continues it/)).toBeTruthy());
    expect(screen.queryByText(/does not start this by itself/)).toBeNull();
  });

  // Spec: 20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c
  it("says a waiting run waits, with its progress, offers Stop and shows no spinner", async () => {
    status = {
      ...ready,
      ready: false,
      missing: 45_300,
      build: { ...ready.build, running: true, waiting_for_analysis: true, done: 1200, total: 46_500 },
    };
    mount();
    const line = await screen.findByText(
      "Waiting for the analysis of new songs to finish; 1,200 of 46,500 song vectors made.",
    );
    expect(line.querySelector(".animate-spin")).toBeNull();
    expect(screen.queryByText(/Making the song vectors \(/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    await waitFor(() => expect(calls.some((call) => call.path === "/api/web/text-search/backfill/stop")).toBe(true));
  });

  // Spec: 20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c
  it("tells a person who can already search that the waiting songs can't be found yet, with no spinner", async () => {
    status = {
      ...ready,
      missing: 45_300,
      build: { ...ready.build, running: true, waiting_for_analysis: true, done: 1200, total: 46_500 },
    };
    mount();
    const line = await screen.findByText(
      "Waiting for the analysis of new songs to finish; 1,200 of 46,500 song vectors made. Songs without a vector can’t be found yet.",
    );
    expect(line.querySelector(".animate-spin")).toBeNull();
    expect(screen.queryByText(/Still making song vectors/)).toBeNull();
  });

  // Spec: 20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c
  it("shows the waiting run in the Song vectors panel as a sentence and Stop, with no Build button", async () => {
    status = {
      ...ready,
      missing: 45_300,
      build: { ...ready.build, running: true, waiting_for_analysis: true, done: 1200, total: 46_500 },
    };
    prefs.mode = "expert";
    mount();
    const sentence = "Waiting for the analysis of new songs to finish; 1,200 of 46,500 song vectors made.";
    await waitFor(() => expect(screen.getAllByText(sentence, { exact: false }).length).toBeGreaterThan(0));
    expect(screen.getAllByRole("button", { name: "Stop" }).length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: "Build" })).toBeNull();
    expect(document.querySelector(".animate-spin")).toBeNull();
  });

  // Spec: 20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c
  it("says in Simple mode, with counts, that results cover part of the library after a Stop", async () => {
    status = { ...ready, with_vector: 3, missing: 900, build: { ...ready.build, mode: "stopped" } };
    mount();
    await screen.findByText("Results cover only part of the library: 3 of 903 songs have a vector.");
  });

  // Spec: 20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c
  it("does not say results cover part of the library when nothing is missing or a run is going", async () => {
    mount();
    await screen.findByLabelText("Describe the music");
    expect(screen.queryByText(/cover only part/)).toBeNull();
    cleanup();
    status = { ...ready, missing: 9, build: { ...ready.build, running: true, done: 1, total: 10 } };
    mount();
    await screen.findByText(/Still making song vectors/);
    expect(screen.queryByText(/cover only part/)).toBeNull();
  });

  // Spec: 20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c
  it("shows why Build did not start, next to the button", async () => {
    status = { ...ready, ready: false, missing: 5, with_vector: 0, build: { ...ready.build, mode: "not_started" } };
    failing = "The model could not be loaded.";
    mount();
    fireEvent.click(await screen.findByRole("button", { name: "Build" }));
    await screen.findByText("The model could not be loaded.");
  });
});
