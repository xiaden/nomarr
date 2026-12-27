import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PreferencesProvider } from "@/lib/preferences";

import { NavidromeConnection } from "./Navidrome";

const posted: unknown[] = [];

vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string) => {
      if (path === "/api/web/preferences") return { data: { mode: "simple", seen_intros: [], open_layers: [] } };
      if (path === "/api/web/config") return { data: { navidrome_api_url: "http://old", navidrome_api_key: null } };
      if (path === "/api/web/api-key/navidrome-clients") return { data: [] };
      return { data: {} };
    },
    POST: async (path: string, init?: { body?: unknown }) => {
      if (path === "/api/web/config") posted.push(init?.body);
      return { data: {} };
    },
  },
  unwrap: (result: { data: unknown }) => result.data,
}));

afterEach(cleanup);

describe("Navidrome connection", () => {
  // Spec: 20261222-034755-stored-configuration-holds-only-known-valid-keys-and-the-web-sees-and-ch
  // Proves: Startup seeds missing keys and keeps what the admin changed
  it("keeps the saved API key when the key field is left empty", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <PreferencesProvider>
          <NavidromeConnection />
        </PreferencesProvider>
      </QueryClientProvider>,
    );
    const save = () => screen.getByRole("button", { name: "Save" });
    const key = screen.getByLabelText("API key");

    fireEvent.change(key, { target: { value: "temp" } });
    fireEvent.change(key, { target: { value: "" } });
    expect((save() as HTMLButtonElement).disabled).toBe(true);

    fireEvent.change(screen.getByLabelText("Navidrome address"), { target: { value: "http://new" } });
    fireEvent.click(save());

    await waitFor(() => expect(posted.length).toBeGreaterThan(0));
    await waitFor(() => expect((save() as HTMLButtonElement).disabled).toBe(true));
    expect(posted).toEqual([{ key: "navidrome_api_url", value: "http://new" }]);
  });
});
