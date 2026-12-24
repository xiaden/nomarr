import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Curate } from "@/areas/curate/Curate";
import { Explore } from "@/areas/explore/Explore";
import { Playlists } from "@/areas/playlists/Playlists";
import { PreferencesProvider } from "@/lib/preferences";

let libraries: { file_count: number }[] | null;

vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string) => {
      if (path === "/api/web/library") return libraries ? { data: { libraries } } : new Promise(() => undefined);
      if (path === "/api/web/preferences") return { data: { mode: "simple", seen_intros: [], open_layers: [] } };
      return new Promise(() => undefined);
    },
  },
  unwrap: (result: { data: unknown }) => result.data,
}));

const AREAS = [
  ["Explore", <Explore />, /^Nothing to explore yet\./, "Map"],
  ["Curate", <Curate />, /^Nothing to check yet\./, "Seasonal"],
  ["Make a mix", <Playlists />, /there are none yet\./, "Start from"],
] as const;

function mount(area: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <PreferencesProvider>
        <MemoryRouter>{area}</MemoryRouter>
      </PreferencesProvider>
    </QueryClientProvider>,
  );
}

afterEach(cleanup);

describe("an area with no songs", () => {
  // Spec: 20261224-001016-an-area-with-no-songs-to-work-with-says-why-it-is-empty-and-links-to-hom
  // Proves: show one sentence that says why the area is empty and a link to Home
  it.each(AREAS)("%s says why it is empty and links to Home", async (_name, area, sentence, normal) => {
    for (const none of [[], [{ file_count: 0 }]]) {
      libraries = none;
      mount(area);
      await screen.findByText(sentence);
      expect(screen.getByRole("link", { name: "Go to Home" }).getAttribute("href")).toBe("/");
      expect(screen.queryAllByText(normal)).toEqual([]);
      cleanup();
    }
  });

  // Spec: 20261224-001016-an-area-with-no-songs-to-work-with-says-why-it-is-empty-and-links-to-hom
  // Proves: They show their normal content as soon as one library holds a song. While Nomarr does not know yet they do not call the library empty.
  it.each(AREAS)(
    "%s shows its normal content with songs, and while Nomarr does not know yet",
    async (_n, area, s, normal) => {
      for (const some of [[{ file_count: 0 }, { file_count: 3 }], null]) {
        libraries = some;
        mount(area);
        expect((await screen.findAllByText(normal)).length).toBeGreaterThan(0);
        expect(screen.queryByText(s)).toBeNull();
        cleanup();
      }
    },
  );
});
