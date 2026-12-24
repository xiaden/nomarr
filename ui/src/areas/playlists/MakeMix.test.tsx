import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PreferencesProvider } from "@/lib/preferences";

import { MakeMix } from "./MakeMix";

const posts: Array<{ path: string; body: Record<string, unknown> }> = [];
const state = {
  search: "ok" as "ok" | "empty" | "error" | "pending",
  total: 22,
  returned: 1,
  trackCount: 1,
  moodReady: true,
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
        return { data: { files: state.search === "empty" ? [] : files, total: state.total } };
      }
      if (path === "/api/web/song-mix/backbones")
        return { data: { backbones: [{ backbone_id: "effnet", songs: 10 }], default: "effnet" } };
      if (path === "/api/web/mood-mix/status")
        return { data: { ready: state.moodReady, building: !state.moodReady, moods: ["happy", "sad"] } };
      // Expert mode keeps every Advanced section open, so the tests can read the options.
      return { data: { mode: "expert", seen_intros: [], open_layers: [] } };
    },
    PATCH: async () => ({ data: { mode: "expert", seen_intros: [], open_layers: [] } }),
    POST: async (path: string, init: { body: Record<string, unknown> }) => {
      posts.push({ path, body: init.body });
      if (path === "/api/web/navidrome/playlist/static")
        return { data: { m3u_content: "#EXTM3U", track_count: state.trackCount } };
      if (path === "/api/web/library/file/by-ids") {
        const asked = init.body.file_ids as string[];
        return { data: { files: files.filter((file) => asked.includes(file.file_id)) } };
      }
      const songs = Array.from({ length: state.returned }, (_, i) => ({
        file_id: `res-${i}`,
        title: `Result${i}`,
        artist: "X",
        album: "",
        // A mix from a mood alone measures no closeness.
        score: path === "/api/web/mood-mix" && !init.body.file_id ? null : 0.5,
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

function Where() {
  return <output data-testid="where">{useLocation().search}</output>;
}

function mount(at = "/playlists") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <PreferencesProvider>
        <MemoryRouter initialEntries={[at]}>
          <MakeMix />
          <Where />
        </MemoryRouter>
      </PreferencesProvider>
    </QueryClientProvider>,
  );
}

const where = () => new URLSearchParams(screen.getByTestId("where").textContent ?? "");
const startFrom = (name: string) => fireEvent.click(screen.getByRole("button", { name: new RegExp(`^${name}`) }));
const makeMix = () => screen.getByRole("button", { name: "Make mix" }) as HTMLButtonElement;

async function pick(box: string, song: string) {
  const input = screen.getByLabelText(box);
  fireEvent.change(input, { target: { value: "s" } });
  const picker = input.closest("label")!.parentElement!;
  fireEvent.click(await within(picker).findByRole("button", { name: new RegExp(`^${song} `) }));
}

beforeEach(() => {
  posts.length = 0;
  state.search = "ok";
  state.total = 22;
  state.returned = 1;
  state.trackCount = 1;
  state.moodReady = true;
});
afterEach(cleanup);

describe("Make a mix: one screen, four starts", () => {
  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  // Proves: Each start makes its mix with the one API call that does it.
  it("makes a mix from one song with the alchemy call, and sends the mood mix call when a mood is kept", async () => {
    mount();
    expect(makeMix().disabled).toBe(true);
    expect(screen.getByText("Pick a song to make a mix.")).toBeTruthy();
    await pick("Find a song", "SongB");
    expect(screen.getByText("SongB · Artist1", { selector: "p" })).toBeTruthy();
    fireEvent.click(makeMix());
    await waitFor(() => expect(posts.filter((p) => p.path.startsWith("/api/web/song-mix"))).toHaveLength(1));
    expect(posts.find((p) => p.path === "/api/web/song-mix/alchemy")!.body).toEqual({
      add: [{ file_id: "tok-1", weight: 1 }],
      subtract: [],
      count: 25,
      backbone_id: undefined,
      seasonal_songs: "exclude",
    });

    fireEvent.click(screen.getByRole("button", { name: "happy" }));
    fireEvent.click(makeMix());
    await waitFor(() => expect(posts.some((p) => p.path === "/api/web/mood-mix")).toBe(true));
    expect(posts.find((p) => p.path === "/api/web/mood-mix")!.body).toEqual({
      file_id: "tok-1",
      mood: "happy",
      count: 25,
      seasonal_songs: "exclude",
    });
  });

  // Spec: 20261223-220639-a-mood-mix-without-a-seed-song-draws-at-random-from-the-songs-whose-mood
  // Proves: It needs no index, and each song's score is empty because no closeness was measured.
  it("makes a mix from a mood alone, without a song, the mood mix index or a closeness score", async () => {
    state.moodReady = false;
    mount();
    startFrom("A mood");
    expect(screen.getByText("Pick a mood to make a mix.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "sad" }));
    expect(makeMix().disabled).toBe(false);
    fireEvent.click(makeMix());
    await screen.findByDisplayValue("Sad mix");
    expect(posts.find((p) => p.path === "/api/web/mood-mix")!.body).toEqual({
      mood: "sad",
      count: 25,
      seasonal_songs: "exclude",
    });
    expect(screen.queryByTitle("How close it sounds")).toBeNull();
  });

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  // Proves: song to song uses the song path between two different songs
  it("makes a path with two picked songs, refuses a song to itself, and says what is missing", async () => {
    mount();
    startFrom("Song to song");
    expect(screen.getByText("Pick a start song to make a path.")).toBeTruthy();
    await pick("Find a start song", "SongA");
    expect(screen.getByText("Pick an end song to make a path.")).toBeTruthy();
    await pick("Find an end song", "SongA");
    expect(screen.getByText("Pick two different songs.")).toBeTruthy();
    expect(makeMix().disabled).toBe(true);
    await pick("Find an end song", "SongB");
    expect(makeMix().disabled).toBe(false);
    fireEvent.click(makeMix());
    await waitFor(() => expect(posts.filter((p) => p.path === "/api/web/song-mix/path")).toHaveLength(1));
    expect(posts.find((p) => p.path === "/api/web/song-mix/path")!.body).toEqual({
      start_file_id: "tok-0",
      end_file_id: "tok-1",
      length: 25,
      backbone_id: undefined,
      seasonal_songs: "exclude",
    });
  });

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  // Proves: a picker that takes one song closes its list once it has it
  it("closes the result list of a picker that takes one song once it has it", async () => {
    mount();
    startFrom("Song to song");
    await pick("Find a start song", "SongA");
    expect((screen.getByLabelText("Find a start song") as HTMLInputElement).value).toBe("");
    expect(screen.queryByRole("button", { name: /^SongB / })).toBeNull();
    expect(screen.getByText("SongA · Artist0", { selector: "p" })).toBeTruthy();
  });

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  // Proves: a song counts with weight 1 unless one was typed
  it("makes a blend of songs to add and subtract, each with weight 1", async () => {
    mount();
    startFrom("A blend");
    expect(screen.getByText("Pick at least one song to add to make a mix.")).toBeTruthy();
    await pick("Find a song to add", "SongA");
    await pick("Find a song to subtract", "SongB");
    fireEvent.click(makeMix());
    await waitFor(() => expect(posts.filter((p) => p.path === "/api/web/song-mix/alchemy")).toHaveLength(1));
    expect(posts.find((p) => p.path === "/api/web/song-mix/alchemy")!.body).toMatchObject({
      add: [{ file_id: "tok-0", weight: 1 }],
      subtract: [{ file_id: "tok-1", weight: 1 }],
      count: 25,
    });
  });

  // Spec: 20261223-055921-a-song-path-or-alchemy-mix-is-refused-when-its-songs-backbone-or-length-
  // Proves: when more songs are added or subtracted than the constant allows
  it("marks a song already added, keeps one song off both sides, and says when the side is full", async () => {
    mount();
    startFrom("A blend");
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

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  // Proves: sound model, weights and seasonal choice sit behind Advanced, and a song counts with weight 1 unless one was typed
  it("keeps the mix's weights, sound model and seasonal choice in the options, with the seasonal default exclude", async () => {
    mount();
    startFrom("A blend");
    await pick("Find a song to add", "SongA");
    fireEvent.change(screen.getByLabelText("Weight of SongA"), { target: { value: "99" } });
    const seasonal = screen.getByLabelText("Seasonal songs") as HTMLSelectElement;
    expect(seasonal.value).toBe("exclude");
    fireEvent.change(seasonal, { target: { value: "include" } });
    fireEvent.click(makeMix());
    await waitFor(() => expect(posts.filter((p) => p.path === "/api/web/song-mix/alchemy")).toHaveLength(1));
    expect(posts.find((p) => p.path === "/api/web/song-mix/alchemy")!.body).toMatchObject({
      add: [{ file_id: "tok-0", weight: 10 }],
      seasonal_songs: "include",
    });
  });
});

describe("Make a mix: the form is the address", () => {
  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  // Proves: The form lives in the address, so a link can fill in the start, songs, mood and options
  it("writes what is picked into the address and reads a link back into the form with song names", async () => {
    const first = mount();
    await pick("Find a song", "SongB");
    expect(where().get("song")).toBe("tok-1");
    fireEvent.click(screen.getByRole("button", { name: "sad" }));
    expect(where().get("mood")).toBe("sad");
    first.unmount();

    mount("/playlists?start=path&song=tok-0&end=tok-1&len=40");
    await screen.findByText("SongA · Artist0");
    await screen.findByText("SongB · Artist1");
    expect((screen.getByLabelText(/Songs in the mix/) as HTMLInputElement).value).toBe("40");
  });

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  // Proves: a link that says auto makes its mix once on arrival
  it("makes the mix at once for a link from the map, and takes `auto` out of the address", async () => {
    mount("/playlists?start=song&song=tok-1&auto=1");
    await screen.findByText("1 of 25 songs");
    expect(posts.filter((p) => p.path === "/api/web/song-mix/alchemy")).toHaveLength(1);
    expect(where().has("auto")).toBe(false);
    expect(where().get("song")).toBe("tok-1");
  });
});

describe("Make a mix: the result", () => {
  // Spec: 20261224-111054-a-result-list-says-what-it-was-made-from
  // Proves: A list stays labelled with the search or form that made it, and says so when that has changed since.
  it("names a result after what made it, says when the form moved on, and gives a new result its own name", async () => {
    mount();
    startFrom("Song to song");
    await pick("Find a start song", "SongA");
    await pick("Find an end song", "SongB");
    fireEvent.click(makeMix());
    await screen.findByText("SongA to SongB");
    expect(screen.queryByText(/to update the result below/)).toBeNull();
    const name = screen.getByLabelText("Playlist name") as HTMLInputElement;
    expect(name.value).toBe("SongA to SongB");
    fireEvent.change(name, { target: { value: "My own" } });

    await pick("Find an end song", "SongC");
    expect(screen.getByText(/Press Make mix to update the result below/)).toBeTruthy();
    expect(screen.getByText("SongA to SongB")).toBeTruthy();
    expect((screen.getByLabelText("Playlist name") as HTMLInputElement).value).toBe("My own");

    fireEvent.click(makeMix());
    await screen.findByText("SongA to SongC");
    expect(screen.queryByText(/to update the result below/)).toBeNull();
    expect((screen.getByLabelText("Playlist name") as HTMLInputElement).value).toBe("SongA to SongC");
  });

  // Spec: 20261224-111054-a-result-list-says-what-it-was-made-from
  // Proves: A list stays labelled with the search or form that made it, and says so when that has changed since.
  it("keeps the mood a list was made with and says the form changed after it", async () => {
    mount("/playlists?start=song&song=tok-1&mood=happy");
    await screen.findByText("SongB · Artist1");
    fireEvent.click(makeMix());
    await screen.findByText("1 of 25 songs");
    expect(screen.queryByText(/Press Make mix to update/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "sad" }));
    await screen.findByText(/Press Make mix to update/);
    expect((screen.getByLabelText("Playlist name") as HTMLInputElement).value).toBe("Like SongB, happy");
  });

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  // Proves: The form says what is missing until it can make a mix
  it("says why Make mix is disabled, including a length outside the bounds", async () => {
    mount("/playlists?start=path&song=tok-0&end=tok-1");
    await screen.findByText("SongB · Artist1");
    fireEvent.change(screen.getByLabelText(/Songs in the mix/), { target: { value: "2" } });
    expect(screen.getByText("The path length must be from 3 to 200.")).toBeTruthy();
    expect(makeMix().disabled).toBe(true);
    expect(screen.getByText("Songs in the mix (3 to 200)")).toBeTruthy();
  });

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  // Proves: while the mood mix index is not ready a mix from a song and a mood waits, says why and links to Settings
  it("waits for the mood mix index and points to Settings for its rebuild", async () => {
    state.moodReady = false;
    mount("/playlists?start=song&song=tok-1&mood=happy");
    await screen.findByText("The mood mix index is not ready yet.");
    expect(makeMix().disabled).toBe(true);
    expect(screen.getByRole("link", { name: "Rebuild indexes in Settings" }).getAttribute("href")).toBe(
      "/settings?section=indexes",
    );
  });

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  // Proves: The mood mix holds up to 100 songs and takes the seasonal choice but no sound model, and the form says so.
  it("holds a mood mix to 100 songs and turns off the sound model it does not use", async () => {
    mount("/playlists?start=song&song=tok-1&mood=happy&len=101");
    await screen.findByText("SongB · Artist1");
    expect(screen.getByText("A mix with a mood must be from 1 to 100.")).toBeTruthy();
    expect((screen.getByLabelText("Seasonal songs") as HTMLSelectElement).disabled).toBe(false);
  });
});
