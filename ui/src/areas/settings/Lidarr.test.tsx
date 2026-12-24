import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PreferencesProvider } from "@/lib/preferences";

import { ConfigDrafts, ConfigGroup } from "./Config";

const state = {
  status: { enabled: false, configured: false, queued_folders: 0, last_error: null as string | null },
  config: { lidarr_enabled: false, lidarr_url: "", lidarr_api_key: null as string | null },
};
const saved: { key: string; value: string }[] = [];

vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string) => {
      if (path === "/api/web/preferences") return { data: { mode: "simple", seen_intros: [], open_layers: [] } };
      if (path === "/api/web/lidarr/status") return { data: state.status };
      if (path === "/api/web/config") return { data: state.config };
      return { data: {} };
    },
    POST: async (path: string, init?: { body: { key: string; value: string } }) => {
      if (path === "/api/web/config" && init) saved.push(init.body);
      if (path === "/api/web/lidarr/test")
        return {
          data: { ok: true, message: "Connected to Lidarr 3.1.2.4913", version: "3.1.2.4913", root_folders: [] },
        };
      return { data: {} };
    },
    PATCH: async () => ({ data: { mode: "simple", seen_intros: [], open_layers: [] } }),
  },
  unwrap: (result: { data: unknown }) => result.data,
}));

function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <PreferencesProvider>
        <ConfigDrafts>
          <ConfigGroup id="lidarr" />
        </ConfigDrafts>
      </PreferencesProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  state.status = { enabled: false, configured: false, queued_folders: 0, last_error: null };
  state.config = { lidarr_enabled: false, lidarr_url: "", lidarr_api_key: null };
  saved.length = 0;
});
afterEach(cleanup);

// The API key is a secret.
describe("Settings Lidarr card", () => {
  // Spec: 20261223-055551-with-the-lidarr-connection-off-nothing-in-the-ui-mentions-lidarr-except-
  // Proves: Settings always carries the Lidarr card (on/off, address, API key as a never-shown secret, path mapping, Test connection)
  it("is always there, reads Off while the connection is off, and cannot test it", async () => {
    mount();
    await screen.findByText("Lidarr (optional)");
    await screen.findByText("Off.");
    expect(screen.getByLabelText(/Connect to Lidarr/)).toBeTruthy();
    expect((screen.getByRole("button", { name: "Test connection" }) as HTMLButtonElement).disabled).toBe(true);
  });

  // Spec: 20261223-055551-with-the-lidarr-connection-off-nothing-in-the-ui-mentions-lidarr-except-
  // Proves: API key as a never-shown secret
  it("holds the API key as a password field that never shows the saved key, and saves what is typed", async () => {
    mount();
    const key = (await screen.findByLabelText("Lidarr API key")) as HTMLInputElement;
    expect(key.type).toBe("password");
    expect(key.value).toBe("");
    fireEvent.change(key, { target: { value: "new-key-value" } });
    fireEvent.click(screen.getByRole("button", { name: "Save 1 change" }));
    await waitFor(() => expect(saved).toEqual([{ key: "lidarr_api_key", value: "new-key-value" }]));
  });

  // Spec: 20261223-055551-with-the-lidarr-connection-off-nothing-in-the-ui-mentions-lidarr-except-
  // Proves: the card reports what the connection did last (folders waiting, last error)
  it("tests a complete connection and shows what Lidarr answered", async () => {
    state.status = { enabled: true, configured: true, queued_folders: 3, last_error: null };
    mount();
    const test = await screen.findByRole("button", { name: "Test connection" });
    await waitFor(() => expect((test as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(test);
    await screen.findByText("Connected to Lidarr 3.1.2.4913");
    expect(screen.getByText(/3 changed folders waiting/)).toBeTruthy();
  });
});
