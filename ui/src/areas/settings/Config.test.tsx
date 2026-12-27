import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PreferencesProvider } from "@/lib/preferences";

import { ConfigDrafts, ConfigGroup } from "./Config";

vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string) =>
      path === "/api/web/preferences" ? { data: { mode: "expert", seen_intros: [], open_layers: [] } } : { data: {} },
  },
  unwrap: (result: { data: unknown }) => result.data,
}));

afterEach(cleanup);

describe("Settings", () => {
  // Spec: 20261227-061835-an-empty-secret-field-keeps-the-saved-secret
  // Proves: It is not saved, also after something was typed in it and removed again.
  it("has nothing to save once a typed secret is removed again", async () => {
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <PreferencesProvider>
          <ConfigDrafts>
            <ConfigGroup id="spotify" />
          </ConfigDrafts>
        </PreferencesProvider>
      </QueryClientProvider>,
    );
    const type = (label: string, value: string) =>
      fireEvent.change(screen.getByLabelText(label), { target: { value } });
    await screen.findByLabelText("Spotify client secret");

    type("Spotify client secret", "temp");
    expect(screen.getByRole("button", { name: "Save 1 change" })).toBeTruthy();
    type("Spotify client secret", "");
    expect(screen.queryByRole("button", { name: /^Save/ })).toBeNull();

    // Any other field can be emptied.
    type("Spotify client ID", "x");
    type("Spotify client ID", "");
    expect(screen.getByRole("button", { name: "Save 1 change" })).toBeTruthy();
  });
});
