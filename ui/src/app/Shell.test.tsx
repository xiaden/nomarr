import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PreferencesProvider } from "@/lib/preferences";
import type { Library } from "@/lib/libraries";
import type { StatusSnapshot } from "@/lib/status";

import { describeActivity } from "./activity";
import { Shell } from "./Shell";

vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string) => ({
      data:
        path === "/api/web/text-search/status"
          ? {
              installed: false,
              ready: false,
              missing: 0,
              unreadable: 0,
              with_vector: 0,
              libraries: [],
              build: { running: false, mode: "on" },
            }
          : { mode: "simple", seen_intros: [], open_layers: [], libraries: [] },
    }),
  },
  unwrap: (result: { data: unknown }) => result.data,
}));
vi.mock("@/lib/status", async (original) => ({
  ...(await original<typeof import("@/lib/status")>()),
  useStatusStream: () => undefined,
}));

vi.mock("@/lib/player", () => ({ usePlayer: () => ({ song: null }) }));
vi.mock("./PlayerBar", () => ({ PlayerBar: () => null }));

afterEach(cleanup);

const library = { library_id: "main", library_uuid: "u1", file_count: 46464, file_write_mode: "full" } as Library;

function snapshot(pipeline: Record<string, unknown>): StatusSnapshot {
  return {
    libraries: [{ library_uuid: "u1", name: "Main", pipeline, scan: null }],
    calibration: { generating: false, generation_error: null, applying: false, apply_progress: { done: 0, total: 0 } },
  } as unknown as StatusSnapshot;
}

describe("app shell", () => {
  // One top bar marks the current area with aria-current, not colour alone.
  it("marks the current area tab and Settings with aria-current", () => {
    const client = new QueryClient();
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={["/curate"]}>
          <PreferencesProvider>
            <Shell />
          </PreferencesProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    // The top bar and the phone's bottom bar each mark it; the one that is hidden by the screen width is not shown.
    const current = screen.getAllByRole("link", { current: "page" });
    expect(new Set(current.map((a) => a.textContent))).toEqual(new Set(["Curate"]));
    expect(screen.getByRole("link", { name: "Settings" }).getAttribute("aria-current")).toBeNull();
  });

  // Spec: 20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls
  it("has five areas, a Settings gear, the mode switch, and an activity line that links to Home", () => {
    const client = new QueryClient();
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={["/"]}>
          <PreferencesProvider>
            <Shell />
          </PreferencesProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    const names = screen.getAllByRole("navigation", { name: "Areas" }).map((nav) =>
      within(nav)
        .getAllByRole("link")
        .map((a) => a.textContent),
    );
    for (const list of names) expect(list).toEqual(["Home", "Explore", "Playlists", "Curate", "Research"]);
    expect(names).toHaveLength(2);
    expect(screen.queryByRole("link", { name: "Pipeline" })).toBeNull();
    expect(screen.getByRole("link", { name: "Settings" }).getAttribute("href")).toBe("/settings");
    expect(screen.getByRole("group", { name: "Mode" })).toBeTruthy();
    expect(
      screen
        .getByTitle(/Connecting|Up to date|Live/)
        .closest("a")
        ?.getAttribute("href"),
    ).toBe("/");
  });

  // The activity line says what Nomarr is doing now, with progress, from existing status data.
  it("describes a running step with its progress, and nothing when idle", () => {
    const writing = snapshot({
      scan_state: "scanned",
      ml_state: "ML_processed",
      calibration_state: "calibrated",
      tag_write_state: "writing",
      pending_write_count: 15260,
    });
    expect(describeActivity([library], writing)).toBe("Writing tags · 31,204 / 46,464");
    const idle = snapshot({
      scan_state: "scanned",
      ml_state: "ML_processed",
      calibration_state: "calibrated",
      tag_write_state: "written",
      pending_write_count: 0,
    });
    expect(describeActivity([library], idle)).toBeNull();
  });
});
