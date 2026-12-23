import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PreferencesProvider } from "@/lib/preferences";

import { MoodMix } from "./MoodMix";
import { SongAlchemy } from "./SongAlchemy";
import { SongPath } from "./SongPath";

const posts: Array<{ path: string; body: Record<string, unknown> }> = [];
const state = {
  search: "ok" as "ok" | "empty" | "error" | "pending",
  returned: 1,
  trackCount: 1,
};
const files = Array.from({ length: 22 }, (_, i) => ({
  file_id: `tok-${i}`,
  title: `Song${String.fromCharCode(65 + i)}`,
  artist: `Artist${i}`,
  path: `${i}.flac`,
}));

vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string) => {
      if (path === "/api/web/library/file/search") {
        if (state.search === "pending") return new Promise(() => undefined);
        if (state.search === "error") return { error: { detail: "boom" }, data: undefined };
        return { data: { files: state.search === "empty" ? [] : files } };
      }
      if (path === "/api/web/song-mix/backbones")
        return { data: { backbones: [{ backbone_id: "effnet", songs: 10 }], default: "effnet" } };
      if (path === "/api/web/mood-mix/status") return { data: { ready: true, building: false, moods: ["happy"] } };
      // Expert mode keeps every Advanced section open, so the tests can read the options.
      return { data: { mode: "expert", seen_intros: [], open_layers: [] } };
    },
    PATCH: async () => ({ data: { mode: "expert", seen_intros: [], open_layers: [] } }),
    POST: async (path: string, init: { body: Record<string, unknown> }) => {
      posts.push({ path, body: init.body });
      if (path === "/api/web/navidrome/playlist/static")
        return { data: { m3u_content: "#EXTM3U", track_count: state.trackCount } };
      const songs = Array.from({ length: state.returned }, (_, i) => ({
        file_id: `res-${i}`,
        title: `Result${i}`,
        artist: "X",
        album: "",
        score: 0.5,
      }));
      return { data: { songs, backbone_id: "effnet" } };
    },
  },
  unwrap: (result: { data?: unknown; error?: { detail?: string } }) => {
    if (result.error) throw new Error(result.error.detail ?? "failed");
    return result.data;
  },
}));
vi.mock("@/lib/playlists", () => ({ download: vi.fn() }));
vi.mock("@/ui/PlayButton", () => ({ PlayButton: () => null }));

function mount(children: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <PreferencesProvider>{children}</PreferencesProvider>
    </QueryClientProvider>,
  );
}

async function pick(box: string, song: string) {
  const input = screen.getByLabelText(box);
  fireEvent.change(input, { target: { value: "s" } });
  const picker = input.closest("label")!.parentElement!;
  fireEvent.click(await within(picker).findByRole("button", { name: new RegExp(`^${song} `) }));
}

beforeEach(() => {
  posts.length = 0;
  state.search = "ok";
  state.returned = 1;
  state.trackCount = 1;
});
afterEach(cleanup);

describe("Song path review fixes", () => {
  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  it("shows the length bounds as numbers, not as braces", async () => {
    mount(<SongPath />);
    expect(await screen.findByText("Songs in the path (3 to 200)")).toBeTruthy();
    expect(document.body.textContent).not.toContain("{PATH_MIN_LENGTH}");
  });

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  it("names a result after the request that made it, says when the form moved on, and gives a new result its own name", async () => {
    mount(<SongPath />);
    await pick("Find a start song", "SongA");
    await pick("Find an end song", "SongB");
    fireEvent.click(screen.getByRole("button", { name: "Make path" }));
    await screen.findByText("SongA to SongB");
    expect(screen.queryByText(/to update the result below/)).toBeNull();
    const name = screen.getByLabelText("Playlist name") as HTMLInputElement;
    expect(name.value).toBe("Path SongA to SongB");
    fireEvent.change(name, { target: { value: "My own" } });

    await pick("Find an end song", "SongC");
    expect(screen.getByText(/Press Make path to update the result below/)).toBeTruthy();
    expect(screen.getByText("SongA to SongB")).toBeTruthy();
    expect((screen.getByLabelText("Playlist name") as HTMLInputElement).value).toBe("My own");

    fireEvent.click(screen.getByRole("button", { name: "Make path" }));
    await screen.findByText("SongA to SongC");
    expect(screen.queryByText(/to update the result below/)).toBeNull();
    expect((screen.getByLabelText("Playlist name") as HTMLInputElement).value).toBe("Path SongA to SongC");
  });

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  it("says why Make path is disabled, including a length outside the bounds hidden in Advanced", async () => {
    mount(<SongPath />);
    expect(screen.getByText("Pick a start song to make a path.")).toBeTruthy();
    await pick("Find a start song", "SongA");
    expect(screen.getByText("Pick an end song to make a path.")).toBeTruthy();
    await pick("Find an end song", "SongB");
    fireEvent.change(screen.getByLabelText(/Songs in the path/), { target: { value: "2" } });
    expect(screen.getByText("The path length must be from 3 to 200.")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Make path" }) as HTMLButtonElement).disabled).toBe(true);
  });

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  it("offers seasonal songs in Advanced with the default exclude, and sends the choice", async () => {
    mount(<SongPath />);
    await pick("Find a start song", "SongA");
    await pick("Find an end song", "SongB");
    const select = screen.getByLabelText("Seasonal songs") as HTMLSelectElement;
    expect(select.value).toBe("exclude");
    fireEvent.click(screen.getByRole("button", { name: "Make path" }));
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0]!.body.seasonal_songs).toBe("exclude");
    fireEvent.change(select, { target: { value: "include" } });
    fireEvent.click(screen.getByRole("button", { name: "Make path" }));
    await waitFor(() => expect(posts).toHaveLength(2));
    expect(posts[1]!.body.seasonal_songs).toBe("include");
  });

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  it("says N of M songs when fewer come back, and what a download left out", async () => {
    state.returned = 2;
    state.trackCount = 1;
    mount(<SongPath />);
    await pick("Find a start song", "SongA");
    await pick("Find an end song", "SongB");
    fireEvent.click(screen.getByRole("button", { name: "Make path" }));
    await screen.findByText("2 of 25 songs");
    fireEvent.click(screen.getByRole("button", { name: /Download playlist/ }));
    await screen.findByText("1 of 2 songs are in the file; the rest were left out.");
  });

  it("explains the sound model in both tabs with the same words and names no model", async () => {
    const first = mount(<SongPath />);
    const pathText = (await screen.findByText(/The sound model is the analysis/)).textContent;
    expect(pathText).not.toMatch(/Effnet|Musicnn/i);
    first.unmount();
    mount(<SongAlchemy />);
    expect((await screen.findByText(/The sound model is the analysis/)).textContent).toBe(pathText);
  });
});

describe("Song picker states", () => {
  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  it("says when it is searching, when the search failed and when nothing matches", async () => {
    state.search = "pending";
    const first = mount(<SongPath />);
    fireEvent.change(screen.getAllByLabelText("Find a start song")[0]!, { target: { value: "s" } });
    await screen.findByText("Searching…");
    first.unmount();

    state.search = "error";
    const second = mount(<SongPath />);
    fireEvent.change(screen.getByLabelText("Find a start song"), { target: { value: "s" } });
    await screen.findByText("Search failed: boom");
    second.unmount();

    state.search = "empty";
    mount(<SongPath />);
    fireEvent.change(screen.getByLabelText("Find a start song"), { target: { value: "s" } });
    await screen.findByText("No songs match.");
  });
});

describe("Song alchemy review fixes", () => {
  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  it("shows the mix length as numbers and says what Make mix needs", async () => {
    mount(<SongAlchemy />);
    expect(screen.getByText("Pick at least one song to add to make a mix.")).toBeTruthy();
    expect(await screen.findByText("Songs in the mix (1 to 200)")).toBeTruthy();
    expect(screen.getByLabelText("Seasonal songs")).toBeTruthy();
    expect((screen.getByLabelText("Seasonal songs") as HTMLSelectElement).value).toBe("exclude");
  });

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  it("marks a song already added, keeps one song off both sides, and says when the side is full", async () => {
    mount(<SongAlchemy />);
    await pick("Find a song to add", "SongA");
    const addPicker = screen.getByLabelText("Find a song to add").closest("label")!.parentElement!;
    const subPicker = screen.getByLabelText("Find a song to subtract").closest("label")!.parentElement!;
    fireEvent.change(screen.getByLabelText("Find a song to subtract"), { target: { value: "s" } });
    const onOther = await within(subPicker).findByRole("button", { name: /^SongA .*On the other side/ });
    expect((onOther as HTMLButtonElement).disabled).toBe(true);
    const added = within(addPicker).getByRole("button", { name: /^SongA .*Added/ });
    expect((added as HTMLButtonElement).disabled).toBe(true);

    for (let i = 1; i < 20; i += 1) await pick("Find a song to add", `Song${String.fromCharCode(65 + i)}`);
    expect(await within(addPicker).findByText(/the most songs it can take \(20\)/)).toBeTruthy();
    const extra = within(addPicker).getByRole("button", { name: /^SongU / });
    expect((extra as HTMLButtonElement).disabled).toBe(true);
  });
});

describe("Mood mix uses the shared song picker", () => {
  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  it("picks a seed through the picker and sends it unchanged", async () => {
    mount(<MoodMix />);
    expect(screen.getByText("No seed song picked yet. Search above.")).toBeTruthy();
    await pick("Find a seed song", "SongB");
    expect(screen.getByText("Seed: SongB · Artist1")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Make mix" }));
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0]).toEqual({ path: "/api/web/mood-mix", body: { file_id: "tok-1", mood: "happy", count: 50 } });
  });
});
