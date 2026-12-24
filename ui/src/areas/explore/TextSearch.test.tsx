import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PreferencesProvider } from "@/lib/preferences";

import { TextSearch } from "./TextSearch";

const calls: Array<{ path: string; body?: Record<string, unknown> }> = [];
const downloads: Array<{ name: string; text: string }> = [];
let status: Record<string, unknown>;
const prefs = { mode: "simple", seen_intros: [] as string[], open_layers: [] as string[] };

vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string) => {
      if (path === "/api/web/text-search/status") {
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
      <MemoryRouter>
        <PreferencesProvider>
          <TextSearch />
        </PreferencesProvider>
      </MemoryRouter>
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
    expect(screen.getByText("match 0.61")).toBeTruthy();
    expect(calls[0]).toEqual({
      path: "/api/web/text-search",
      body: { query: "rainy late-night jazz", limit: 50, mood: null },
    });

    fireEvent.click(screen.getByRole("button", { name: "Download playlist" }));
    await waitFor(() => expect(downloads).toHaveLength(1));
    expect(calls[1].body).toEqual({ file_ids: ["a1", "a2"], playlist_name: "rainy late-night jazz" });
    expect(downloads[0].name).toBe("rainy late-night jazz.m3u");
  });

  // Spec: 20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak
  it("says that no song can be found yet, and where to follow it, while the song vectors are being made", async () => {
    status = {
      ...ready,
      ready: false,
      missing: 40,
      build: { ...ready.build, running: true, done: 3, total: 40 },
    };
    mount();
    await screen.findByText(/No song can be found by description yet/);
    expect(screen.getByRole("link", { name: "See Prepare search on Home" })).toBeTruthy();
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
    fireEvent.click(screen.getByRole("button", { name: "Download playlist" }));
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

  const notReady = { ...ready, ready: false, missing: 0, with_vector: 0 };

  // Spec: 20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c
  it("says one sentence with a link to Prepare search on Home when no song can be found yet", async () => {
    status = { ...notReady, missing: 12 };
    mount();
    await screen.findByText(/No song can be found by description yet/);
    const link = screen.getByRole("link", { name: "See Prepare search on Home" });
    expect(link.getAttribute("href")).toBe("/?step=search");
    // The work and its buttons live on Home, not here.
    expect(screen.queryByRole("button", { name: /Build|Stop|Try again/ })).toBeNull();
    expect((screen.getByRole("button", { name: "Search" }) as HTMLButtonElement).disabled).toBe(true);
  });

  // Spec: 20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c
  it("counts unreadable songs in the total of the partial-coverage sentence, with the link to Home", async () => {
    status = { ...ready, with_vector: 3, missing: 900, unreadable: 7 };
    mount();
    await screen.findByText(/Results cover only part of the library: 3 of 910 songs can be found by description\./);
    expect(screen.getByRole("link", { name: "See Prepare search on Home" })).toBeTruthy();
    expect((screen.getByRole("button", { name: "Search" }) as HTMLButtonElement).disabled).toBe(true);
  });

  // Spec: 20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c
  it("says the partial-coverage sentence while a run goes on, and says nothing when every song is ready", async () => {
    status = { ...ready, missing: 9, build: { ...ready.build, running: true, done: 1, total: 10 } };
    mount();
    await screen.findByText(/Results cover only part of the library/);
    cleanup();
    status = ready;
    mount();
    await screen.findByLabelText("Describe the music");
    expect(screen.queryByText(/cover only part/)).toBeNull();
    expect(screen.queryByRole("link", { name: "See Prepare search on Home" })).toBeNull();
  });

  // Spec: 20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c
  it("keeps reading the status slowly while songs still wait for a vector", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      status = { ...ready, missing: 5 };
      mount();
      await screen.findByText(/Results cover only part of the library/);
      status = { ...ready };
      await vi.advanceTimersByTimeAsync(11_000);
      await waitFor(() => expect(screen.queryByText(/cover only part/)).toBeNull());
    } finally {
      vi.useRealTimers();
    }
  });
});
