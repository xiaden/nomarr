import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PreferencesProvider } from "@/lib/preferences";

import { Advanced } from "./Layers";

const server = { mode: "simple", seen_intros: [] as string[], open_layers: [] as string[] };
const patches: Array<Record<string, unknown>> = [];

vi.mock("@/lib/api", () => ({
  api: {
    GET: async () => ({ data: { ...server } }),
    PATCH: async (_path: string, init: { body: Record<string, unknown> }) => {
      patches.push(init.body);
      Object.assign(server, init.body);
      return { data: { ...server } };
    },
  },
  unwrap: (result: { data: unknown }) => result.data,
}));

function mount(children: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <PreferencesProvider>{children}</PreferencesProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  Object.assign(server, { mode: "simple", seen_intros: [], open_layers: [] });
  patches.length = 0;
});
afterEach(cleanup);

describe("Advanced", () => {
  it("is a collapsed row in Simple, and stays open once opened by hand", async () => {
    const first = mount(
      <Advanced id="t.one" title="Danger">
        <p>power tool</p>
      </Advanced>,
    );
    const row = await screen.findByRole("button", { name: /Advanced · Danger/ });
    expect(screen.queryByText("power tool")).toBeNull();

    fireEvent.click(row);
    await waitFor(() => expect(screen.getByText("power tool")).toBeTruthy());
    await waitFor(() => expect(server.open_layers).toEqual(["advanced:t.one"]));

    // A later visit (new page load, same account) starts open.
    first.unmount();
    mount(
      <Advanced id="t.one" title="Danger">
        <p>power tool</p>
      </Advanced>,
    );
    expect(await screen.findByText("power tool")).toBeTruthy();
  });

  it("in Expert is open and offers 'Show in Simple'", async () => {
    server.mode = "expert";
    mount(
      <Advanced id="t.two">
        <p>power tool</p>
      </Advanced>,
    );
    expect(await screen.findByText("power tool")).toBeTruthy();
    expect(screen.getByRole("button", { name: /Show in Simple/ })).toBeTruthy();
  });
});

describe("preferences", () => {
  // Spec: 20261221-073412-ui-preferences-start-simple-update-partially-and-refuse-malformed-values opening
  // two layers quickly must not drop one (stale closure in preferences.tsx).
  // Spec: 20261221-073412-ui-preferences-start-simple-update-partially-and-refuse-malformed-values
  it("keeps both layers when two are opened in the same tick", async () => {
    mount(
      <>
        <Advanced id="a" title="A">
          <p>a body</p>
        </Advanced>
        <Advanced id="b" title="B">
          <p>b body</p>
        </Advanced>
      </>,
    );
    const rowA = await screen.findByRole("button", { name: /Advanced · A/ });
    const rowB = screen.getByRole("button", { name: /Advanced · B/ });
    fireEvent.click(rowA);
    fireEvent.click(rowB);
    await waitFor(() => expect([...server.open_layers].sort()).toEqual(["advanced:a", "advanced:b"]));
    expect(screen.getByText("a body")).toBeTruthy();
    expect(screen.getByText("b body")).toBeTruthy();
  });
});
