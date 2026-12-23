import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Reacquire } from "./Formats";

const state = {
  status: { enabled: false, configured: false, queued_folders: 0, last_error: null as string | null },
  requests: [] as { song_id: string; outcome: string; detail: string | null; requested_at: number }[],
};
const sent: unknown[] = [];

const song = (id: string, title: string) => ({
  file_id: id,
  title,
  artist: "Abba",
  album: "Arrival",
  path: `/music/Abba/${title}.opus`,
  source: "mp3 128k",
});

vi.mock("@/ui/PlayButton", () => ({ PlayButton: () => null }));
vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string) => {
      if (path === "/api/web/lidarr/status") return { data: state.status };
      if (path === "/api/web/lidarr/requests") return { data: { requests: state.requests } };
      if (path === "/api/web/format-conversion/reacquire") {
        return {
          data: {
            groups: [{ reason: "mp3 under 224k", total: 2, songs: [song("a", "Dancing Queen"), song("b", "Money")] }],
          },
        };
      }
      return { data: {} };
    },
    POST: async (path: string, init: { body: unknown }) => {
      if (path === "/api/web/lidarr/reacquire") sent.push(init.body);
      return { data: { accepted: 1 } };
    },
  },
  unwrap: (result: { data: unknown }) => result.data,
}));

function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <Reacquire />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  state.status = { enabled: false, configured: false, queued_folders: 0, last_error: null };
  state.requests = [];
  sent.length = 0;
});
afterEach(cleanup);

// Spec: 20261223-055551-with-the-lidarr-connection-off-nothing-in-the-ui-mentions-lidarr-except- the
// connection is optional and off by default; "with it off, nothing in the UI mentions Lidarr except the
// Settings card".
// Spec: 20261223-055551-with-the-lidarr-connection-off-nothing-in-the-ui-mentions-lidarr-except-
describe("Curate Re-acquire and the optional Lidarr connection", () => {
  it("says nothing about Lidarr while the connection is off or incomplete", async () => {
    for (const status of [
      { enabled: false, configured: false },
      { enabled: true, configured: false },
    ]) {
      state.status = { ...state.status, ...status };
      const view = mount();
      await screen.findByText("Dancing Queen", { exact: false });
      await new Promise((resolve) => setTimeout(resolve, 20));
      expect(document.body.textContent ?? "").not.toMatch(/lidarr/i);
      expect(screen.getAllByRole("button", { name: /Dismiss/ })).toHaveLength(2);
      view.unmount();
    }
  });

  it("offers Send to Lidarr per song and for every song shown once the connection is on", async () => {
    state.status = { enabled: true, configured: true, queued_folders: 0, last_error: null };
    mount();
    fireEvent.click(await screen.findByRole("button", { name: "Send to Lidarr: Dancing Queen" }));
    await waitFor(() => expect(sent).toEqual([{ song_ids: ["a"], force: false }]));

    fireEvent.click(await screen.findByRole("button", { name: /Send to Lidarr: 2 shown/ }));
    await waitFor(() => expect(sent[1]).toEqual({ song_ids: ["a", "b"], force: false }));
  });

  it("shows what became of each sent song, and offers another try only where it did not work", async () => {
    state.status = { enabled: true, configured: true, queued_folders: 0, last_error: null };
    state.requests = [
      { song_id: "a", outcome: "grabbed", detail: "Abba - Arrival [FLAC]", requested_at: 1 },
      { song_id: "b", outcome: "no_lossless", detail: "4 releases found, none lossless", requested_at: 1 },
    ];
    mount();
    await screen.findByText(/Lidarr is downloading: Abba - Arrival \[FLAC\]/);
    expect(screen.getByText(/No lossless release found/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Send to Lidarr: Dancing Queen" })).toBeNull();
    expect(screen.getByRole("button", { name: "Send to Lidarr: Money" }).textContent).toContain("Try again");
  });
});
