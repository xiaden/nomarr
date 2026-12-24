import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PointGrid } from "./libraryMap";
import { AreaResult, LineResult } from "./MapResults";

const asked: Array<{ path: string; body: { token?: string; indices?: number[]; file_ids?: string[] } }> = [];
let stale = false;

vi.mock("@/lib/api", () => ({
  api: {
    POST: async (path: string, init: { body: { token?: string; indices?: number[]; file_ids?: string[] } }) => {
      asked.push({ path, body: init.body });
      if (path === "/api/web/library-map/songs") {
        if (stale) return { response: { status: 409 }, error: { detail: "changed" }, data: undefined };
        return {
          response: { status: 200 },
          data: {
            songs: (init.body.indices ?? []).map((index) => ({
              index,
              file_id: `tok-${index}`,
              title: `Song ${index}`,
              artist: `Artist ${index}`,
              album: "",
            })),
          },
        };
      }
      return { data: { m3u_content: "#EXTM3U", track_count: 1, playlist_name: "x" } };
    },
  },
  unwrap: (result: { data?: unknown; error?: { detail?: string } }) => {
    if (result.error) throw new Error(result.error.detail ?? "failed");
    return result.data;
  },
}));
vi.mock("@/lib/playlists", () => ({ download: vi.fn() }));
vi.mock("@/ui/PlayButton", () => ({ PlayButton: () => null }));

// 30 x 30 points: 900 songs, so an area can hold more than one list takes.
const x = new Float32Array(900);
const y = new Float32Array(900);
for (let i = 0; i < 900; i++) {
  x[i] = ((i % 30) + 0.5) / 30;
  y[i] = (Math.floor(i / 30) + 0.5) / 30;
}
const grid = new PointGrid(x, y, 32);

function mount(children: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>{children}</MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  asked.length = 0;
  stale = false;
});
afterEach(cleanup);

describe("Area on the map", () => {
  // Spec: 20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map
  // Proves: The page says how many songs the box holds and how many the playlist takes, up to 200, and names only those; titles are asked for in batches of at most 200.
  it("says how many songs the area holds, names 25 of them, and takes up to 200 when asked", async () => {
    mount(
      <AreaResult
        area={{ left: 0, top: 0, right: 1, bottom: 1 }}
        x={x}
        y={y}
        token="7-900"
        backbone={undefined}
        family="Rock"
        onStale={() => undefined}
      />,
    );
    expect(screen.getByRole("heading", { name: "900 songs here" })).toBeTruthy();
    expect(screen.getByText("Mostly Rock. The playlist takes 25, spread across the area.")).toBeTruthy();
    await screen.findByLabelText("Songs in the area");
    const first = asked.find((call) => call.path === "/api/web/library-map/songs")!;
    expect(first.body.token).toBe("7-900");
    expect(first.body.indices).toHaveLength(25);
    expect((screen.getByLabelText("Playlist name") as HTMLInputElement).value).toBe("Map area, Rock");

    fireEvent.change(screen.getByLabelText("Songs in the playlist"), { target: { value: "200" } });
    await waitFor(() => expect(screen.getByText(/A playlist file holds at most 200 songs\./)).toBeTruthy());
    await waitFor(() => expect(asked.some((call) => call.body.indices?.length === 200)).toBe(true));
  });

  // Spec: 20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map
  // Proves: An empty box asks for a bigger one.
  it("says when no song is in the box", () => {
    mount(
      <AreaResult
        area={{ left: 0, top: 0, right: 0.001, bottom: 0.001 }}
        x={x}
        y={y}
        token="7-900"
        backbone={undefined}
        family={undefined}
        onStale={() => undefined}
      />,
    );
    expect(screen.getByText("No songs there")).toBeTruthy();
    expect(asked).toHaveLength(0);
  });

  // Spec: 20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map
  // Proves: When the map was drawn again since its points were read, the list is not shown and the points are read again.
  it("asks for the map to be read again when the server says it changed", async () => {
    stale = true;
    let staleCalls = 0;
    mount(
      <AreaResult
        area={{ left: 0, top: 0, right: 1, bottom: 1 }}
        x={x}
        y={y}
        token="7-900"
        backbone={undefined}
        family={undefined}
        onStale={() => (staleCalls += 1)}
      />,
    );
    await waitFor(() => expect(staleCalls).toBe(1));
    expect(screen.queryByLabelText("Songs in the area")).toBeNull();
  });
});

describe("Line on the map", () => {
  // Spec: 20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map
  // Proves: The playlist has the order shown.
  it("names the songs along the line and downloads them in the same order", async () => {
    mount(
      <LineResult
        line={{ from: [0.02, 0.5], to: [0.98, 0.5] }}
        grid={grid}
        x={x}
        y={y}
        token="7-900"
        backbone={undefined}
        onStale={() => undefined}
      />,
    );
    await screen.findByLabelText("Songs along the line");
    expect(screen.getByRole("heading", { name: "A 25-song trip" })).toBeTruthy();
    const indices = asked.find((call) => call.path === "/api/web/library-map/songs")!.body.indices!;
    const along = indices.map((i) => x[i]!);
    expect(along).toEqual([...along].sort((a, b) => a - b));
    fireEvent.click(screen.getByRole("button", { name: /Download playlist/ }));
    await waitFor(() => expect(asked.some((call) => call.path === "/api/web/navidrome/playlist/static")).toBe(true));
    expect(asked.find((call) => call.path === "/api/web/navidrome/playlist/static")!.body.file_ids).toEqual(
      indices.map((i) => `tok-${i}`),
    );
  });
});
