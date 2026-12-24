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
  // Spec: 20261224-111054-the-page-says-when-songs-were-left-out-of-a-playlist-file
  // Proves: When a playlist file holds fewer songs than were asked for, a list is cut to a limit, or songs cannot be found by search yet, the page says how many of all songs are covered.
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
  // Proves: When a playlist file holds fewer songs than were asked for, a list is cut to a limit, or songs cannot be found by search yet, the page says how many of all songs are covered.
  it("says when the server left songs out, and where the server copy went", async () => {
    reply.trackCount = 1;
    reply.savedPath = "/playlists/Big.m3u";
    mount(["a", "b"], "Big");
    fireEvent.click(screen.getByRole("button", { name: /Download playlist/ }));
    await screen.findByText("1 of 2 songs are in the file; the rest were left out.");
    expect(screen.getByText("A copy was also saved to /playlists/Big.m3u.")).toBeTruthy();
  });
});
