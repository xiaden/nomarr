import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PreferencesProvider } from "@/lib/preferences";

import { Research } from "./Research";

const prefs = { mode: "simple", seen_intros: [] as string[], open_layers: [] as string[] };

vi.mock("@/lib/api", () => ({
  api: { GET: async () => ({ data: { ...prefs } }), PATCH: async () => ({ data: { ...prefs } }) },
  unwrap: (result: { data: unknown }) => result.data,
}));

function mount(mode: "simple" | "expert") {
  prefs.mode = mode;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <PreferencesProvider>
        <MemoryRouter initialEntries={["/research"]}>
          <Research />
        </MemoryRouter>
      </PreferencesProvider>
    </QueryClientProvider>,
  );
}

afterEach(cleanup);

describe("Research landing", () => {
  // Spec: 20261223-224409-research-lists-only-experiments-and-work-on-models
  // Proves: Research has the tabs for experiments and model work.
  it("lists the experiments and the model pages as links", async () => {
    mount("simple");
    for (const name of ["Compare", "Duels", "Moods", "Score charts", "Models", "Inspect a song"]) {
      expect((await screen.findByRole("link", { name: new RegExp(name) })).getAttribute("href")).toMatch(
        /^\/research\?tab=/,
      );
    }
    expect(screen.queryByRole("link", { name: /Cut-offs/ })).toBeNull();
    expect(screen.queryByRole("link", { name: /Relations|Embeddings/ })).toBeNull();
  });

  // Spec: 20261223-224409-research-lists-only-experiments-and-work-on-models
  // Proves: Cut-offs shows in Expert only.
  it("shows Cut-offs in Expert", async () => {
    mount("expert");
    expect(await screen.findByRole("link", { name: /Cut-offs/ })).toBeTruthy();
  });
});
