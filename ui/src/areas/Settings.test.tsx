import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PreferencesProvider } from "@/lib/preferences";

import { SettingsArea } from "./Settings";

const prefs = { mode: "simple", seen_intros: [] as string[], open_layers: [] as string[] };

vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string) => {
      if (path === "/api/web/preferences") return { data: { ...prefs } };
      if (path === "/api/web/libraries") return { data: [] };
      return { data: {} };
    },
    PATCH: async () => ({ data: { ...prefs } }),
    POST: async () => ({ data: {} }),
  },
  unwrap: (result: { data: unknown }) => result.data,
}));

function mount(url: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <PreferencesProvider>
        <MemoryRouter initialEntries={[url]}>
          <SettingsArea />
        </MemoryRouter>
      </PreferencesProvider>
    </QueryClientProvider>,
  );
}

afterEach(cleanup);

// Spec: 20261223-224409-settings-has-one-address-for-each-section-and-a-search-that-finds-every-
describe("Settings sections", () => {
  it("opens the section named in the address and marks it current", () => {
    mount("/settings?section=indexes");
    expect(screen.getByRole("button", { name: "Indexes" }).getAttribute("aria-current")).toBe("page");
    expect(screen.getByRole("button", { name: "Libraries" }).getAttribute("aria-current")).toBeNull();
  });

  it("starts on Libraries when the address names no section", () => {
    mount("/settings");
    expect(screen.getByRole("button", { name: "Libraries" }).getAttribute("aria-current")).toBe("page");
  });

  it("keeps the Navidrome connection in its own section", async () => {
    mount("/settings?section=navidrome");
    await waitFor(() => expect(document.querySelector('[data-control="navidrome"]')).not.toBeNull());
  });
});

// Spec: 20261223-224409-settings-has-one-address-for-each-section-and-a-search-that-finds-every-
describe("Settings search", () => {
  it("finds the index list by a button word and shows where it is", () => {
    mount("/settings");
    fireEvent.change(screen.getByRole("textbox", { name: "Search settings" }), { target: { value: "rebuild" } });
    expect(screen.getByRole("status").textContent).toMatch(/found/);
    expect(screen.getAllByText("Indexes").length).toBeGreaterThan(0);
  });

  it("finds Restart, which sits folded in the Danger zone", () => {
    mount("/settings");
    fireEvent.change(screen.getByRole("textbox", { name: "Search settings" }), { target: { value: "restart" } });
    expect(screen.getByText("Restart Nomarr")).toBeTruthy();
  });

  it("says so when nothing matches", () => {
    mount("/settings");
    fireEvent.change(screen.getByRole("textbox", { name: "Search settings" }), { target: { value: "zzzz" } });
    expect(screen.getByRole("status").textContent).toMatch(/Nothing has that word/);
  });
});
