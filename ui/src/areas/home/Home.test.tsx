import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PreferencesProvider } from "@/lib/preferences";
import type { StatusSnapshot } from "@/lib/status";

import { Home } from "./Home";

const calls: Array<{ path: string; body?: unknown }> = [];
const prefs = { mode: "simple", seen_intros: ["moods-compared"], open_layers: [] as string[] };
let libraries: unknown[];
let search: Record<string, unknown>;

const library = (name: string, uuid: string, files: number, mode = "minimal") => ({
  library_id: name.toLowerCase(),
  library_uuid: uuid,
  name,
  root_path: `/${name.toLowerCase()}`,
  file_count: files,
  file_write_mode: mode,
  library_auto_write: true,
  watch_mode: "poll",
  scanned_at: new Date(Date.now() - 12 * 60_000).toISOString(),
});

const ready = {
  installed: true,
  ready: true,
  missing: 0,
  unreadable: 0,
  with_vector: 4000,
  libraries: [],
  build: {
    running: false,
    waiting_for_analysis: false,
    done: 0,
    total: 0,
    skipped: 0,
    error: null,
    gave_up: false,
    mode: "on",
    waiting_retry: false,
  },
};

vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string) => {
      switch (path) {
        case "/api/web/preferences":
          return { data: { ...prefs } };
        case "/api/web/library":
          return { data: { libraries } };
        case "/api/web/text-search/status":
          return { data: search };
        case "/api/web/config":
          return { data: { tagger_worker_count: 4 } };
        case "/api/web/calibration":
          return { data: { release: 1, songs: 46668, outputs: [] } };
        default:
          return { data: { last_run: Date.parse("2026-12-24T03:12:00"), is_running: false } };
      }
    },
    PATCH: async (_path: string, init: { body: Record<string, unknown> }) => {
      Object.assign(prefs, init.body);
      return { data: { ...prefs } };
    },
    POST: async (path: string, init: { body?: unknown } = {}) => {
      calls.push({ path, body: init.body });
      return { data: {} };
    },
  },
  unwrap: (result: { data: unknown }) => result.data,
}));
vi.mock("./LiveMap", () => ({ LiveMap: () => null }));

const snapshot = (pipeline: Record<string, unknown> = {}): StatusSnapshot =>
  ({
    libraries: [
      {
        library_uuid: "u1",
        name: "Music",
        scan: null,
        pipeline: {
          scan_state: "scanned",
          ml_state: "ML_processed",
          tag_write_state: "written",
          untagged_count: 0,
          pending_write_count: 0,
          write_outcome: null,
          library_auto_write: true,
          file_write_mode: "minimal",
          ...pipeline,
        },
      },
    ],
    calibration: { error: null, applying: false, apply_progress: { done: 0, total: 0 } },
  }) as unknown as StatusSnapshot;

function mount(status?: StatusSnapshot) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  if (status) client.setQueryData(["status"], status);
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <PreferencesProvider>
          <Home />
        </PreferencesProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  calls.length = 0;
  Object.assign(prefs, { mode: "simple", seen_intros: ["moods-compared"], open_layers: [] });
  libraries = [library("Music", "u1", 4000)];
  search = ready;
});
afterEach(cleanup);

describe("Home", () => {
  // Spec: 20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls
  // Proves: The steps are Read files, Analyse, Prepare search and Write tags.
  it("says everything is up to date and lists the four steps", async () => {
    mount(snapshot());
    await screen.findByRole("heading", { name: "Everything is up to date" });
    expect(screen.getByText("Nomarr is watching your library for new music.")).toBeTruthy();
    for (const name of ["Read files", "Analyse", "Prepare search", "Write tags"]) {
      expect(screen.getByRole("button", { name: new RegExp(`^${name}`) })).toBeTruthy();
    }
    expect(screen.getByRole("link", { name: "Make a mix" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^Calibrate/ })).toBeNull();
  });

  // Spec: 20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline
  // Proves: Home shows what the pipeline is doing and what it needs from a person, and has the controls of each step.
  it("opens Read files to its controls and scans on request", async () => {
    mount(snapshot());
    fireEvent.click(await screen.findByRole("button", { name: "Controls for Read files" }));
    const panel = await screen.findByRole("region", { name: "Read files controls" });
    expect(within(panel).getByText("Scan for changes")).toBeTruthy();
    expect(within(panel).getByRole("link", { name: "Settings" }).getAttribute("href")).toBe(
      "/settings?section=libraries",
    );
    fireEvent.click(within(panel).getByRole("button", { name: "Scan now" }));
    await waitFor(() => expect(calls.at(-1)?.path).toBe("/api/web/library/{library_name}/scan/quick"));
  });

  // Spec: 20261225-230657-everyday-controls-are-visible-and-rare-ones-are-folded-away
  // Proves: controls for rare or expert use are folded or shown in Expert
  it("folds Full rescan behind Advanced in Simple and shows it in Expert", async () => {
    mount(snapshot());
    fireEvent.click(await screen.findByRole("button", { name: "Controls for Read files" }));
    await screen.findByRole("region", { name: "Read files controls" });
    expect(screen.queryByRole("button", { name: "Full rescan…" })).toBeNull();
    cleanup();
    prefs.mode = "expert";
    mount(snapshot());
    fireEvent.click(await screen.findByRole("button", { name: "Controls for Read files" }));
    expect(await screen.findByRole("button", { name: "Full rescan…" })).toBeTruthy();
  });

  // Spec: 20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls
  // Proves: What needs a person is listed with the button that solves it.
  it("lists a stopped search under Needs you and continues it", async () => {
    search = { ...ready, with_vector: 2480, missing: 1520, build: { ...ready.build, mode: "stopped" } };
    mount(snapshot());
    const needs = await screen.findByLabelText("Needs you");
    expect(within(needs).getByText("Search is only partly ready")).toBeTruthy();
    fireEvent.click(within(needs).getByRole("button", { name: "Continue" }));
    await waitFor(() => expect(calls.at(-1)?.path).toBe("/api/web/text-search/backfill"));
    expect(screen.getByRole("heading", { name: "One thing needs you" })).toBeTruthy();
  });

  // Spec: 20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline
  // Proves: Home shows what the pipeline is doing and what it needs from a person, and has the controls of each step.
  it("writes what waits from the Write tags row, each file counted once", async () => {
    mount(snapshot({ pending_write_count: 12, tag_write_state: "not_written" }));
    fireEvent.click(await screen.findByRole("button", { name: "Controls for Write tags" }));
    const panel = await screen.findByRole("region", { name: "Write tags controls" });
    expect(within(panel).getByText("12 files have tags that are not written yet.")).toBeTruthy();
    fireEvent.click(within(panel).getByRole("button", { name: "Write 12 files" }));
    await waitFor(() =>
      expect(calls.at(-1)).toMatchObject({
        path: "/api/web/library/{library_name}/write-tag",
        body: { overwrite: "none" },
      }),
    );
    expect(calls).toHaveLength(1);
  });

  // Spec: 20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-
  // Proves: a separate step writes them, only where the library's write mode allows it, and by itself only when automatic writing is on.
  it("says when tags are written, following the choice", async () => {
    mount(snapshot());
    fireEvent.click(await screen.findByRole("button", { name: "Controls for Write tags" }));
    expect(await screen.findByText("Writes by itself once analysis has finished.")).toBeTruthy();
    cleanup();
    libraries = [{ ...library("Music", "u1", 4000), library_auto_write: false }];
    mount(snapshot());
    fireEvent.click(await screen.findByRole("button", { name: "Controls for Write tags" }));
    expect(await screen.findByText("Files change only when you press Write.")).toBeTruthy();
  });
});
