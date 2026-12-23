import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PreferencesProvider } from "@/lib/preferences";

import { MoodMix } from "./MoodMix";

vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string) => {
      if (path === "/api/web/mood-mix/status")
        return { data: { ready: true, building: false, error: null, moods: ["happy", "sad"] } };
      if (path === "/api/web/library/file/search")
        return { data: { files: [{ file_id: "s1", title: "Seed", artist: "Ann", path: "s.flac" }], total: 1 } };
      return { data: { mode: "simple", seen_intros: [], open_layers: [] } };
    },
    PATCH: async () => ({ data: { mode: "simple", seen_intros: [], open_layers: [] } }),
    POST: async () => ({ data: { songs: [{ file_id: "x1", title: "Other", artist: "Bo", score: 0.5 }] } }),
  },
  unwrap: (result: { data: unknown }) => result.data,
}));
vi.mock("@/ui/PlayButton", () => ({ PlayButton: () => null }));

afterEach(cleanup);

describe("Mood mix", () => {
  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  it("keeps the mood a list was made with and says the controls changed after it", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <PreferencesProvider>
          <MoodMix />
        </PreferencesProvider>
      </QueryClientProvider>,
    );
    fireEvent.change(screen.getByLabelText("Find a seed song"), { target: { value: "s" } });
    fireEvent.click(await screen.findByRole("button", { name: /Seed/ }));
    await waitFor(() => expect(screen.getByRole("option", { name: "sad" })).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Make mix" }));
    await screen.findByText("Same kind of happy");
    expect(screen.queryByText(/Press Make mix to update/)).toBeNull();
    fireEvent.change(screen.getByLabelText("Mood"), { target: { value: "sad" } });
    await screen.findByText(/Press Make mix to update/);
    expect(screen.getByText("Same kind of happy")).toBeTruthy();
  });
});
