import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LiveMap } from "./LiveMap";

const reads = { status: 0, points: 0, colours: 0 };
let status: Record<string, unknown>;
let songs = 3;

const tokenNow = () => `${status.built_at_ms}-${songs}`;

const encode = (levels: number[]) => {
  const bytes = new Uint8Array(levels.length * 2);
  levels.forEach((v, i) => {
    bytes[2 * i] = v & 255;
    bytes[2 * i + 1] = v >> 8;
  });
  return btoa(String.fromCharCode(...bytes));
};

vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string) => {
      if (path === "/api/web/library-map/status") {
        reads.status += 1;
        return { data: status };
      }
      if (path === "/api/web/library-map/colours/strongest-mood") {
        reads.colours += 1;
        const codes = btoa(String.fromCharCode(...Array.from({ length: songs }, (_, i) => i % 2)));
        const moods = [
          { name: "Happy", count: 2 },
          { name: "Sad", count: songs - 2 },
        ];
        return { data: { token: tokenNow(), moods, codes, strength: codes } };
      }
      reads.points += 1;
      // As the server does it: old points stay where they were, a new song sorts anywhere in the list (here first), and
      // the revision goes up for placed songs as well as for a map drawn again, which moves every point.
      const moved = (status.built_at_ms as number) * 100;
      const place = Array.from({ length: songs }, (_, i) => moved + (songs - i) * 9000);
      const at = encode(place);
      return { data: { token: tokenNow(), count: songs, x: at, y: at, z: at } };
    },
  },
  unwrap: (result: { data: unknown }) => result.data,
}));
// A short gap, so "not again within the gap" and "again after it" can both be seen in a test.
vi.mock("@/areas/explore/mapData", async (original) => ({
  ...(await original<typeof import("@/areas/explore/mapData")>()),
  LIVE_POINTS_MIN_GAP_MS: 500,
}));

const idle = { running: false, error: null, done: 0, total: 0, kind: "", gave_up: false };
const readyStatus = (n: number) => ({ ready: true, songs: n, built_at_ms: 7, build: idle, waiting: 0 });

function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <LiveMap />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return client;
}

beforeEach(() => {
  reads.status = 0;
  reads.points = 0;
  reads.colours = 0;
  songs = 3;
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("Home's map card", () => {
  // Spec: 20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive
  it("says what is missing before there is a map, shows build progress, and the reason for a failure", async () => {
    status = { ready: false, songs: null, build: idle };
    mount();
    expect(await screen.findByText(/at least 3 songs are analysed/)).toBeTruthy();
    cleanup();

    status = { ready: false, songs: null, build: { ...idle, running: true, done: 40, total: 100 } };
    mount();
    expect(await screen.findByText("Building the library map…")).toBeTruthy();
    expect(screen.getByRole("progressbar").getAttribute("aria-valuenow")).toBe("40");
    cleanup();

    status = { ready: false, songs: null, build: { ...idle, error: "out of memory", gave_up: true } };
    mount();
    expect(await screen.findByText(/Building the library map failed: out of memory/)).toBeTruthy();
    expect(screen.queryByRole("img")).toBeNull();
  });

  // Spec: 20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive
  it("reads the points once, waits out the gap for a changed count, and says how many just arrived", async () => {
    status = readyStatus(3);
    const client = mount();
    await screen.findByText(/^3 songs\. Close together means they sound alike; the colour is the strongest mood\.$/);
    expect(reads.points).toBe(1);

    // Another status read with nothing changed asks for no new points.
    await act(() => client.invalidateQueries({ queryKey: ["library-map", "live-status"] }));
    expect(reads.points).toBe(1);

    songs = 4;
    status = readyStatus(4);
    await act(() => client.invalidateQueries({ queryKey: ["library-map", "live-status"] }));
    // Straight after the first read the gap has not passed, so the points are not read yet.
    expect(reads.points).toBe(1);
    await screen.findByText(/^4 songs\..* 1 just arrived/);
    expect(reads.points).toBe(2);
    // Every song's mood is a costly read, and the song that arrived is bright whatever its mood.
    expect(reads.colours).toBe(1);
    expect(screen.getByRole("img").getAttribute("aria-label")).toMatch(/Map of 4 songs/);
  });

  // Spec: 20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive
  it("shows no new dots after the layout was rebuilt", async () => {
    status = readyStatus(3);
    const client = mount();
    await screen.findByText(/^3 songs\./);
    songs = 5;
    status = { ...readyStatus(5), built_at_ms: 8 };
    // The new points come under another layout revision, so the whole map is drawn again with nothing marked as new.
    await act(() => client.invalidateQueries({ queryKey: ["library-map", "live-status"] }));
    await waitFor(() => expect(screen.getByText(/^5 songs\./)).toBeTruthy());
    expect(screen.queryByText(/just arrived/)).toBeNull();
  });

  // Spec: 20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive
  it("waits while the page is hidden", async () => {
    const visibility = vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
    status = readyStatus(3);
    mount();
    await screen.findByText(/Loading the map/);
    await new Promise((resolve) => setTimeout(resolve, 150));
    expect(reads.points).toBe(0);
    visibility.mockReturnValue("visible");
    document.dispatchEvent(new Event("visibilitychange"));
    await screen.findByText(/^3 songs\./);
    expect(reads.points).toBe(1);
  });

  // Spec: 20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive
  it("names the moods the colours stand for, and one can be singled out", async () => {
    status = readyStatus(3);
    mount();
    const happy = await screen.findByRole("button", { name: "Happy · 2" });
    expect(happy.getAttribute("aria-pressed")).toBe("false");
    fireEvent.click(happy);
    expect(happy.getAttribute("aria-pressed")).toBe("true");
    fireEvent.click(happy);
    expect(happy.getAttribute("aria-pressed")).toBe("false");
  });

  it("links to Explore", async () => {
    status = readyStatus(3);
    mount();
    expect(screen.getByRole("link", { name: "Explore the map" }).getAttribute("href")).toBe("/explore");
  });
});
