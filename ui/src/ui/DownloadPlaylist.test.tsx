import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DownloadPlaylist } from "./DownloadPlaylist";

const posts: Array<{ path: string; body: { file_ids: string[]; playlist_name: string } }> = [];
const downloads: string[] = [];
const reply = { trackCount: 2, savedPath: null as string | null };

vi.mock("@/lib/api", () => ({
  api: {
    POST: async (path: string, init: { body: { file_ids: string[]; playlist_name: string } }) => {
      posts.push({ path, body: init.body });
      return {
        data: {
          m3u_content: "#EXTM3U",
          track_count: reply.trackCount,
          playlist_name: init.body.playlist_name,
          saved_path: reply.savedPath,
        },
      };
    },
  },
  unwrap: (result: { data: unknown }) => result.data,
}));
vi.mock("@/lib/playlists", () => ({ download: (name: string) => downloads.push(name) }));

function mount(ids: string[], name: string) {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  const element = (n: string) => (
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <DownloadPlaylist fileIds={ids} defaultName={n} />
      </MemoryRouter>
    </QueryClientProvider>
  );
  const view = render(element(name));
  return { again: (n: string) => view.rerender(element(n)) };
}

beforeEach(() => {
  posts.length = 0;
  downloads.length = 0;
  reply.trackCount = 2;
  reply.savedPath = null;
});
afterEach(cleanup);

describe("Download playlist", () => {
  // Spec: 20261223-224409-every-song-list-offers-the-same-download-playlist
  // Proves: A name and one button save an .m3u file on the device; nothing is sent to Navidrome, and the text says so.
  it("posts the list in order with the typed name and saves the file", async () => {
    mount(["a", "b"], "Like Alpha");
    fireEvent.change(screen.getByLabelText("Playlist name"), { target: { value: "Mine" } });
    fireEvent.click(screen.getByRole("button", { name: /Download playlist/ }));
    await waitFor(() => expect(downloads).toEqual(["Mine.m3u"]));
    expect(posts).toEqual([
      { path: "/api/web/navidrome/playlist/static", body: { file_ids: ["a", "b"], playlist_name: "Mine" } },
    ]);
    expect(await screen.findByText("Downloaded Mine.m3u to this device.")).toBeTruthy();
    expect(screen.getByText(/sends nothing to Navidrome/)).toBeTruthy();
  });

  // Spec: 20261223-224409-every-song-list-offers-the-same-download-playlist
  // Proves: The name follows the list until the person types their own.
  it("follows a new default name until the person has typed one", () => {
    const view = mount(["a"], "Like Alpha");
    view.again("Like Beta");
    expect((screen.getByLabelText("Playlist name") as HTMLInputElement).value).toBe("Like Beta");
    fireEvent.change(screen.getByLabelText("Playlist name"), { target: { value: "Mine" } });
    view.again("Like Gamma");
    expect((screen.getByLabelText("Playlist name") as HTMLInputElement).value).toBe("Mine");
  });

  // Spec: 20261223-224409-every-song-list-offers-the-same-download-playlist
  // Proves: a longer list sends the first 200 and says how many were left off
  it("sends the first 200 of a longer list and says so", async () => {
    const ids = Array.from({ length: 260 }, (_, i) => `s${i}`);
    mount(ids, "Big");
    expect(screen.getByText("A playlist file holds at most 200 songs. The first 200 of 260 go in.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Download playlist/ }));
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0]!.body.file_ids).toHaveLength(200);
    expect(posts[0]!.body.file_ids[199]).toBe("s199");
  });

  // Spec: 20261224-111054-the-page-says-when-songs-were-left-out-of-a-playlist-file
  // Proves: When a playlist file holds fewer songs than were asked for, the page says how many are in it.
  it("says when the server left songs out, and where the server copy went", async () => {
    reply.trackCount = 1;
    reply.savedPath = "/playlists/Big.m3u";
    mount(["a", "b"], "Big");
    fireEvent.click(screen.getByRole("button", { name: /Download playlist/ }));
    await screen.findByText("1 of 2 songs are in the file; the rest were left out.");
    expect(screen.getByText("A copy was also saved to /playlists/Big.m3u.")).toBeTruthy();
  });
});
