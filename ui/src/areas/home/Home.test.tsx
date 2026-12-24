import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PreferencesProvider } from "@/lib/preferences";
import type { StatusSnapshot } from "@/lib/status";

import { Home } from "./Home";

const calls: Array<{ path: string; body?: unknown }> = [];
const prefs = { mode: "simple", seen_intros: ["moods-calibrated"], open_layers: [] as string[] };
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
        case "/api/web/tag-curation/pending-count":
          return { data: { count: 12, changed_on_disk: 0 } };
        case "/api/web/config":
          return { data: { tagger_worker_count: 4 } };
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
          calibration_state: "calibrated",
          tag_write_state: "written",
          untagged_count: 0,
          uncalibrated_count: 0,
          pending_write_count: 0,
          write_outcome: null,
          library_auto_write: true,
          file_write_mode: "minimal",
          ...pipeline,
        },
      },
    ],
    calibration: { generating: false, generation_error: null, applying: false, apply_progress: { done: 0, total: 0 } },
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
  Object.assign(prefs, { mode: "simple", seen_intros: ["moods-calibrated"], open_layers: [] });
  libraries = [library("Music", "u1", 4000)];
  search = ready;
});
afterEach(cleanup);

describe("Home", () => {
  // Spec: 20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls
  // Proves: Home has a status line and five steps in order: Read files, Analyse, Calibrate, Write tags, Prepare search.
  it("says everything is up to date and lists the five steps", async () => {
    mount(snapshot());
    await screen.findByRole("heading", { name: "Everything is up to date" });
    expect(screen.getByText("Nomarr is watching your library for new music.")).toBeTruthy();
    for (const name of ["Read files", "Analyse", "Calibrate", "Write tags", "Prepare search"]) {
      expect(screen.getByRole("button", { name: new RegExp(`^${name}`) })).toBeTruthy();
    }
    expect(screen.getByRole("link", { name: "Make a mix" })).toBeTruthy();
  });

  // Spec: 20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls
  // Proves: A step opens to a short explanation and its controls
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

  // Spec: 20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline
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
  // Proves: What only a person can solve is listed as needing them, with the button that solves it: files that could not be written, a stopped Prepare search
  it("lists a stopped search under Needs you and continues it", async () => {
    search = { ...ready, with_vector: 2480, missing: 1520, build: { ...ready.build, mode: "stopped" } };
    mount(snapshot());
    const needs = await screen.findByLabelText("Needs you");
    expect(within(needs).getByText("Search is only partly ready")).toBeTruthy();
    fireEvent.click(within(needs).getByRole("button", { name: "Continue" }));
    await waitFor(() => expect(calls.at(-1)?.path).toBe("/api/web/text-search/backfill"));
    expect(screen.getByRole("heading", { name: "One thing needs you" })).toBeTruthy();
  });

  // Spec: 20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls
  // Proves: Write now writes them through the one commit call
  it("writes the waiting Curate edits from the Write tags row", async () => {
    mount(snapshot());
    fireEvent.click(await screen.findByRole("button", { name: "Controls for Write tags" }));
    const panel = await screen.findByRole("region", { name: "Write tags controls" });
    fireEvent.click(within(panel).getByRole("button", { name: "Write 12 edits" }));
    await waitFor(() =>
      expect(calls.at(-1)).toEqual({ path: "/api/web/tag-curation/commit", body: { overwrite: "none" } }),
    );
  });

  // Spec: 20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls
  // Proves: The line under the choice of when to write says what happens as it is set now.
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

  // Spec: 20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls
  // Proves: with one named set for each library when there are several
  it("names each library in a step when there are several", async () => {
    libraries = [library("Music", "u1", 3640), library("Kids", "u2", 360)];
    const two = snapshot();
    two.libraries.push({ ...two.libraries[0], library_uuid: "u2", name: "Kids" });
    mount(two);
    await screen.findByText("Nomarr is watching 2 libraries for new music.");
    fireEvent.click(screen.getByRole("button", { name: "Controls for Read files" }));
    const panel = await screen.findByRole("region", { name: "Read files controls" });
    expect(within(panel).getByText("Kids")).toBeTruthy();
    expect(within(panel).getAllByText("Scan for changes")).toHaveLength(2);
  });

  // Spec: 20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls
  // Proves: Links to make a mix, find a song and check things show from the moment one song has been listened to, whatever the steps are doing.
  it("shows the quick links as soon as some songs are ready, whatever the steps are doing", async () => {
    const links = ["Make a mix", "Find a song", "Things to check"];
    const working = { ml_state: "ML_processing", calibration_state: "not_calibrated", tag_write_state: "not_written" };
    const none = { ...ready, with_vector: 0 };
    search = none;
    mount(snapshot({ ...working, untagged_count: 3999 }));
    await screen.findByRole("heading", { name: "Listening to your music" });
    for (const name of links) expect(screen.getByRole("link", { name })).toBeTruthy();
    cleanup();

    search = { ...ready, with_vector: 2480, missing: 1520, build: { ...ready.build, mode: "stopped" } };
    mount(snapshot());
    await screen.findByLabelText("Needs you");
    for (const name of links) expect(screen.getByRole("link", { name })).toBeTruthy();
    cleanup();

    // Nothing listened to yet: every song still left, or a first scan, when the server sends no count at all.
    search = none;
    for (const early of [
      { ...working, untagged_count: 4000 },
      { ...working, scan_state: "scanning", ml_state: "not_ML_processed", untagged_count: null },
    ]) {
      mount(snapshot(early));
      await screen.findByRole("button", { name: "Controls for Analyse" });
      for (const name of links) expect(screen.queryByRole("link", { name })).toBeNull();
      cleanup();
    }
  });

  // Spec: 20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls
  // Proves: With no library Home asks where the music is.
  it("asks for the music folder when there is no library yet", async () => {
    libraries = [];
    mount();
    await screen.findByRole("heading", { name: "Welcome. Where is your music?" });
    expect(screen.getByText(/Which folder holds the music/)).toBeTruthy();
  });
});
