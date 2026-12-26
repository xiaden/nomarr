import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { FULL_RESCAN_CONFIRM } from "@/copy/pipeline";
import { PreferencesProvider } from "@/lib/preferences";

import { FullRescanControl } from "./controls";

const posts: string[] = [];
vi.mock("@/lib/api", async (original) => ({
  ...(await original<typeof import("@/lib/api")>()),
  api: {
    GET: async () => ({ data: { mode: "simple", seen_intros: [], open_layers: [] } }),
    POST: async (path: string) => {
      posts.push(path);
      return { error: { detail: { code: "LIBRARY_OPERATION_CONFLICT" } }, response: { status: 409 } };
    },
  },
}));
afterEach(cleanup);

// Spec: 20261226-060350-a-request-refused-because-the-library-is-busy-says-so-in-a-plain-sentenc
// Proves: The user can only wait for the scan or tag write to end, so the page says that instead of an error number.
it("a refused full rescan says the library is busy", async () => {
  const library = {
    library_id: "m",
    library_uuid: "u",
    name: "M",
    root_path: "/m",
    file_count: 5,
    file_write_mode: "none",
    library_auto_write: false,
    watch_mode: "off",
  };
  render(
    <QueryClientProvider client={new QueryClient()}>
      <PreferencesProvider>
        <FullRescanControl library={library as never} />
      </PreferencesProvider>
    </QueryClientProvider>,
  );
  fireEvent.click(screen.getByText("Full rescan…"));
  fireEvent.click(await screen.findByRole("button", { name: FULL_RESCAN_CONFIRM.confirm }));
  await waitFor(() => expect(posts.length).toBe(1));
  expect(await screen.findByText(/This library is busy/)).toBeTruthy();
});
