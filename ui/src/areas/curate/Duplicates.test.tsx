import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PreferencesProvider } from "@/lib/preferences";

import { Duplicates } from "./Duplicates";
import { UndoProvider } from "./undo";

const prefs = { mode: "simple", seen_intros: [] as string[], open_layers: [] as string[] };
const member = (id: string, extra: object = {}) => ({
  file_id: id,
  title: `Song ${id}`,
  artist: "Artist",
  album: "Album",
  path: `/music/${id}.opus`,
  file_size: 3_000_000,
  duration_seconds: 200,
  recording_id: null,
  suggested_keeper: false,
  sound_similarity: null,
  sound_doubt: false,
  duration_diff_s: null,
  ...extra,
});
const list = {
  groups: [
    {
      strength: "recording",
      evidence: ["recording", "fingerprint"],
      truncated: 0,
      members: [member("a", { suggested_keeper: true }), member("b", { sound_doubt: true, sound_similarity: 0.63 })],
    },
  ],
  total_groups: 1,
  total_extra_copies: 1,
  by_strength: { recording: 1 },
  reviewed_groups: 0,
  sound_index_ready: true,
};
const post = vi.fn(async (...args: unknown[]) => ({ args, data: { removed: 1, failed: [], pairs: 1 } }));

vi.mock("@/ui/PlayButton", () => ({ PlayButton: () => null }));

vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string) => (path === "/api/web/preferences" ? { data: { ...prefs } } : { data: list }),
    PATCH: async () => ({ data: { ...prefs } }),
    POST: (path: string, init: unknown) => post(path, init),
  },
  unwrap: (result: { data: unknown }) => result.data,
}));

function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <PreferencesProvider>
        <UndoProvider>
          <Duplicates />
        </UndoProvider>
      </PreferencesProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => post.mockClear());
afterEach(cleanup);

describe("Curate Duplicates", () => {
  // Spec: 20261224-131634-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c
  // Proves: the user sees the group, the evidence and the differences between its files, and chooses which file to keep
  it("lists the group with its evidence, the suggested copy and the doubt flag", async () => {
    mount();
    expect((await screen.findAllByText("Same MusicBrainz recording")).length).toBeGreaterThan(0);
    expect(screen.getByText("Suggested")).toBeTruthy();
    expect(screen.getByText(/Sounds different from the suggested copy \(0\.63\)/)).toBeTruthy();
  });

  // Spec: 20261224-131634-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c
  // Proves: It never removes, hides or merges a song because it looks like a duplicate: the user sees the group, the evidence and the differences between its files, and chooses which file to keep.
  it("removes nothing until the deletion is confirmed, and names the file to keep", async () => {
    mount();
    fireEvent.click(await screen.findByRole("button", { name: /Remove the other/ }));
    expect(post).not.toHaveBeenCalled();
    fireEvent.click(await screen.findByRole("button", { name: "Delete 1 file" }));
    await waitFor(() => expect(post).toHaveBeenCalled());
    expect(post).toHaveBeenCalledWith("/api/web/duplicates/remove", {
      body: { keep_song_id: "a", remove_song_ids: ["b"] },
    });
  });

  // Spec: 20261224-131634-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c
  // Proves: the user sees the group, the evidence and the differences between its files, and chooses which file to keep
  it("lets the user keep another file than the suggested one", async () => {
    mount();
    fireEvent.click(await screen.findByRole("radio", { name: /Keep Song b/ }));
    fireEvent.click(screen.getByRole("button", { name: /Remove the other/ }));
    fireEvent.click(await screen.findByRole("button", { name: "Delete 1 file" }));
    await waitFor(() => expect(post).toHaveBeenCalled());
    expect(post.mock.calls[0]?.[1]).toEqual({ body: { keep_song_id: "b", remove_song_ids: ["a"] } });
  });
});
