import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PreferencesProvider } from "@/lib/preferences";

import { SongAlchemy } from "./SongAlchemy";
import { SongPath } from "./SongPath";

let manyMatches = false;
const posts: Array<{ path: string; body: Record<string, unknown> }> = [];
const files = [
  { file_id: "tok-a", title: "Alpha", artist: "Ann", path: "a.flac" },
  { file_id: "tok-b", title: "Beta", artist: "Bo", path: "b.flac" },
];

vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string) => {
      if (path === "/api/web/library/file/search") return { data: { files, total: manyMatches ? 312 : files.length } };
      if (path === "/api/web/song-mix/backbones")
        return { data: { backbones: [{ backbone_id: "effnet", songs: 10 }], default: "effnet" } };
      return { data: { mode: "simple", seen_intros: [], open_layers: [] } };
    },
    PATCH: async () => ({ data: { mode: "simple", seen_intros: [], open_layers: [] } }),
    POST: async (path: string, init: { body: Record<string, unknown> }) => {
      posts.push({ path, body: init.body });
      return { data: { songs: [], backbone_id: "effnet" } };
    },
  },
  unwrap: (result: { data: unknown }) => result.data,
}));
vi.mock("@/ui/PlayButton", () => ({ PlayButton: () => null }));

function mount(children: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <PreferencesProvider>{children}</PreferencesProvider>
    </QueryClientProvider>,
  );
}

async function pick(box: string, song: string) {
  const input = screen.getByLabelText(box);
  fireEvent.change(input, { target: { value: "a" } });
  const picker = input.closest("label")!.parentElement!;
  fireEvent.click(await within(picker).findByRole("button", { name: new RegExp(song) }));
}

beforeEach(() => {
  posts.length = 0;
  manyMatches = false;
});
afterEach(cleanup);

describe("Song path", () => {
  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  it("makes a path with two picked songs and one button, and keeps the power tools behind Advanced", async () => {
    mount(<SongPath />);
    const go = screen.getByRole("button", { name: "Make path" });
    expect((go as HTMLButtonElement).disabled).toBe(true);
    await pick("Find a start song", "Alpha");
    await pick("Find an end song", "Beta");
    expect((go as HTMLButtonElement).disabled).toBe(false);
    expect(screen.getByRole("button", { name: /How does it work/ })).toBeTruthy();
    expect(screen.queryByLabelText(/Songs in the path/)).toBeNull();
    fireEvent.click(go);
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0]).toEqual({
      path: "/api/web/song-mix/path",
      body: {
        start_file_id: "tok-a",
        end_file_id: "tok-b",
        length: 25,
        backbone_id: undefined,
        seasonal_songs: "exclude",
      },
    });
  });

  // Spec: 20261223-055921-a-song-path-or-alchemy-mix-is-refused-when-its-songs-backbone-or-length-
  it("does not offer a path from a song to itself", async () => {
    mount(<SongPath />);
    await pick("Find a start song", "Alpha");
    await pick("Find an end song", "Alpha");
    expect(screen.getByText("Pick two different songs.")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Make path" }) as HTMLButtonElement).disabled).toBe(true);
  });
});

describe("Song alchemy", () => {
  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  it("needs a song to add, then sends adds and subtracts with weight 1 by default", async () => {
    mount(<SongAlchemy />);
    const go = screen.getByRole("button", { name: "Make mix" });
    expect((go as HTMLButtonElement).disabled).toBe(true);
    await pick("Find a song to add", "Alpha");
    await pick("Find a song to subtract", "Beta");
    expect((go as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(go);
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0]!.body).toMatchObject({
      add: [{ file_id: "tok-a", weight: 1 }],
      subtract: [{ file_id: "tok-b", weight: 1 }],
      count: 50,
    });
  });

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  it("tells a person who sees only the first matches to type more, and says nothing when all are shown", async () => {
    mount(<SongPath />);
    await pick("Find a start song", "Alpha");
    expect(screen.queryByText(/type more to narrow/)).toBeNull();
    manyMatches = true;
    fireEvent.change(screen.getByLabelText("Find a start song"), { target: { value: "al" } });
    await screen.findByText("Showing the first 2 matches; type more to narrow them.");
  });
});
