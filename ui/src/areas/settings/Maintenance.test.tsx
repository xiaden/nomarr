import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PreferencesProvider } from "@/lib/preferences";

import { Maintenance } from "./Maintenance";

const server = { mode: "simple", seen_intros: [] as string[], open_layers: [] as string[] };

vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string) =>
      path === "/api/web/preferences" ? { data: { ...server } } : { data: { assignments: 0, songs: 0 } },
    PATCH: async (_path: string, init: { body: Record<string, unknown> }) => {
      Object.assign(server, init.body);
      return { data: { ...server } };
    },
    POST: async () => ({ data: {} }),
  },
  unwrap: (result: { data: unknown }) => result.data,
}));

function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <PreferencesProvider>
        <Maintenance />
      </PreferencesProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => Object.assign(server, { mode: "simple", seen_intros: [], open_layers: [] }));
afterEach(cleanup);

describe("Settings Danger zone", () => {
  // Spec: 20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline
  // Proves: controls for rare or expert use are folded or shown in Expert
  it("keeps Clear library data, Clear research data and Restart out of Simple until Advanced is opened", async () => {
    mount();
    await screen.findByText(/Danger zone/);
    expect(screen.queryByRole("button", { name: "Clear" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Restart" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Clear research data" })).toBeNull();
    fireEvent.click(screen.getByText(/Danger zone/));
    await waitFor(() => expect(screen.getByRole("button", { name: "Clear" })).toBeTruthy());
    expect(screen.getByRole("button", { name: "Restart" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Clear research data" })).toBeTruthy();
  });
});
