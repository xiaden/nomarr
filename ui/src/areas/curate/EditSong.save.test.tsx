import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PreferencesProvider } from "@/lib/preferences";

import { EditSong } from "./EditSong";

const sent: unknown[] = [];
const tag = (key: string, value: string) => ({ key, value, is_nomarr: false });

vi.mock("@/ui/PlayButton", () => ({ PlayButton: () => null }));
vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string) => {
      if (path === "/api/web/preferences") return { data: { mode: "simple", seen_intros: [], open_layers: [] } };
      if (path === "/api/web/library/file/search")
        return { data: { files: [{ file_id: "f", title: "Song", artist: "Typo", album: "", path: "/m/s.mp3" }] } };
      return { data: { path: "/m/s.mp3", tags: [tag("artist", "Typo"), tag("artists", "Typo"), tag("title", "T")] } };
    },
    PATCH: async (_path: string, init: { body: unknown }) => {
      sent.push(init.body);
      return { data: {} };
    },
  },
  unwrap: (result: { data: unknown }) => result.data,
}));

afterEach(cleanup);

describe("Edit one song: artist and artists in one save", () => {
  // Spec: 20261223-194624-renaming-merging-splitting-or-removing-an-artist-in-curate-also-changes-
  // Proves: An artist edit in Curate changes the same value in artists too
  it("lets one follow the other only when the other was not typed", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <PreferencesProvider>
          <EditSong />
        </PreferencesProvider>
      </QueryClientProvider>,
    );
    const type = (label: string, value: string) =>
      fireEvent.change(screen.getByLabelText(label), { target: { value } });
    const save = async (count: number) => {
      fireEvent.click(screen.getByRole("button", { name: "Save" }));
      await waitFor(() => expect(screen.queryByRole("button", { name: "Save" })).toBeNull());
      expect(sent.length).toBe(count);
    };
    type("Find a song to edit", "song");
    fireEvent.click(await screen.findByRole("button", { name: /Song/ }));
    await screen.findByLabelText("artist");

    type("artist", "Correct");
    await save(1);
    type("artist", "Correct");
    type("artists", "Typo; Guest");
    await save(3);

    expect(sent).toEqual([
      { name: "artist", values: ["Correct"], keep_other: false },
      { name: "artist", values: ["Correct"], keep_other: true },
      { name: "artists", values: ["Typo", "Guest"], keep_other: true },
    ]);
  });
});
