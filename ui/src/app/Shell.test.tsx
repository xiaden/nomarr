import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PreferencesProvider } from "@/lib/preferences";
import type { Library } from "@/lib/libraries";
import type { StatusSnapshot } from "@/lib/status";

import { describeActivity } from "./activity";
import { Shell } from "./Shell";

vi.mock("@/lib/api", () => ({
  api: { GET: async () => ({ data: { mode: "simple", seen_intros: [], open_layers: [], libraries: [] } }) },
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
    const current = screen.getAllByRole("link", { current: "page" });
    expect(current.map((a) => a.textContent)).toEqual(["Curate"]);
    expect(screen.getByRole("link", { name: "Settings" }).getAttribute("aria-current")).toBeNull();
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
