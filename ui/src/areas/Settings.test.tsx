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

describe("Settings sections", () => {
  // Spec: 20261224-111054-the-open-tab-is-in-the-address
  // Proves: The tab, section or filled-in form shown on a page is part of its address, so that other pages can link to it.
  it("opens the section named in the address and marks it current", () => {
    mount("/settings?section=indexes");
    expect(screen.getByRole("button", { name: "Indexes" }).getAttribute("aria-current")).toBe("page");
    expect(screen.getByRole("button", { name: "Libraries" }).getAttribute("aria-current")).toBeNull();
  });

  // Spec: 20261224-111054-the-open-tab-is-in-the-address
  // Proves: The tab, section or filled-in form shown on a page is part of its address, so that other pages can link to it.
  it("keeps the Navidrome connection in its own section", async () => {
    mount("/settings?section=navidrome");
    await waitFor(() => expect(document.querySelector('[data-control="navidrome"]')).not.toBeNull());
  });
});

describe("Settings search", () => {
  // Spec: 20261223-224409-settings-has-one-address-for-each-section-and-a-search-that-finds-every-
  // Proves: It finds a control by its section, title, help text, button text or the everyday words listed for it (graphics card for the number of songs analysed at once);
  it("finds the index list by a button word and shows where it is", () => {
    mount("/settings");
    fireEvent.change(screen.getByRole("textbox", { name: "Search settings" }), { target: { value: "rebuild" } });
    expect(screen.getByRole("status").textContent).toMatch(/found/);
    expect(screen.getAllByText("Indexes").length).toBeGreaterThan(0);
  });

  // Spec: 20261223-224409-settings-has-one-address-for-each-section-and-a-search-that-finds-every-
  // Proves: It finds a control by its section, title, help text, button text or the everyday words listed for it (graphics card for the number of songs analysed at once);
  it("finds Restart, which sits folded in the Danger zone", () => {
    mount("/settings");
    fireEvent.change(screen.getByRole("textbox", { name: "Search settings" }), { target: { value: "restart" } });
    expect(screen.getByText("Restart Nomarr")).toBeTruthy();
  });
});
