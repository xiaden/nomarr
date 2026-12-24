import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PreferencesProvider } from "@/lib/preferences";

import { Seasonal } from "./Seasonal";
import { UndoProvider } from "./undo";

const season = (name: string, label: string, kept_out: boolean) => ({
  season: name,
  label,
  start: "01-01",
  end: "01-02",
  in_season: false,
  days_until_start: 9,
  songs: 3,
  kept_out,
});
let seasons = [season("halloween", "Halloween", true), season("st_patricks", "St. Patrick's Day", false)];
const puts: unknown[] = [];

vi.mock("@/ui/PlayButton", () => ({ PlayButton: () => null }));
vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string) => {
      if (path === "/api/web/seasonal") return { data: { seasons, marks: [] } };
      if (path === "/api/web/preferences") return { data: { mode: "simple", seen_intros: [], open_layers: [] } };
      return { data: { songs: [], files: [], total: 0 } };
    },
    PUT: async (path: string, init: { params: { path: { season: string } }; body: { kept_out: boolean } }) => {
      puts.push([path, init.params.path.season, init.body]);
      seasons = seasons.map((s) => (s.season === init.params.path.season ? { ...s, kept_out: init.body.kept_out } : s));
      return { data: {} };
    },
  },
  unwrap: (result: { data: unknown }) => result.data,
}));

beforeEach(() => {
  puts.length = 0;
});
afterEach(cleanup);

const show = () =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <PreferencesProvider>
        <UndoProvider>
          <Seasonal />
        </UndoProvider>
      </PreferencesProvider>
    </QueryClientProvider>,
  );

describe("Seasonal", () => {
  // Spec: 20261224-131634-a-holiday-s-songs-appear-in-that-holiday-s-mix-and-the-user-says-for-eac
  // Proves: For each holiday the user chooses whether its confirmed songs stay out of everyday mixes and the taste profile, or play all year too, because many holidays' songs are ordinary good songs the rest of the year.
  it("shows a switch per season and saves only the one that changed", async () => {
    show();
    const switches = (await screen.findAllByLabelText(/^Keep .* out of everyday mixes$/)) as HTMLInputElement[];
    expect(switches.map((s) => s.checked)).toEqual([true, false]);

    fireEvent.click(switches[0]);

    await waitFor(() =>
      expect(puts).toEqual([["/api/web/seasonal/seasons/{season}", "halloween", { kept_out: false }]]),
    );
    await waitFor(() =>
      expect(
        (screen.getAllByLabelText(/^Keep .* out of everyday mixes$/) as HTMLInputElement[]).map((s) => s.checked),
      ).toEqual([false, false]),
    );
  });
});
