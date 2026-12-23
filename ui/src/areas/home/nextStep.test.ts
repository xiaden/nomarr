import { describe, expect, it } from "vitest";

import type { Library } from "@/lib/libraries";
import type { LibraryStatus, StatusSnapshot } from "@/lib/status";

import { nextStep } from "./nextStep";

// One test per state the line can be in.

const library = { library_uuid: "u1", name: "Music", file_count: 100, file_write_mode: "minimal" } as Library;

type Pipeline = NonNullable<LibraryStatus["pipeline"]>;
const done: Pipeline = {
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
};

function snapshot(pipeline: Partial<Pipeline>, scan: LibraryStatus["scan"] = null): StatusSnapshot {
  return {
    libraries: [{ library_uuid: "u1", name: "Music", pipeline: { ...done, ...pipeline }, scan }],
    calibration: { generating: false, generation_error: null, applying: false, apply_progress: { done: 0, total: 0 } },
  };
}

describe("Home next step", () => {
  it("waits for data before suggesting anything", () => {
    expect(nextStep(undefined, undefined).kind).toBe("connecting");
    expect(nextStep([library], undefined).kind).toBe("connecting");
  });

  it("no library: add one", () => {
    expect(nextStep([], undefined).kind).toBe("add");
  });

  it("a step is running: wait, naming the library", () => {
    const step = nextStep([library], snapshot({ ml_state: "ML_processing", untagged_count: 40 }));
    expect(step).toEqual({ kind: "working", names: ["Music"] });
  });

  it("scanning counts as working", () => {
    const scanning = snapshot(
      { scan_state: "scanning" },
      { status: "running", files_found: 10, files_processed: 3, error: null },
    );
    expect(nextStep([library], scanning).kind).toBe("working");
  });

  it("never scanned: scan it", () => {
    const step = nextStep([library], snapshot({ scan_state: "never", ml_state: "pending", calibration_state: "none" }));
    expect(step).toMatchObject({ kind: "scan", library });
  });

  it("analysed but not written: write tags, with the file count", () => {
    const step = nextStep([library], snapshot({ tag_write_state: "pending", pending_write_count: 12 }));
    expect(step).toEqual({ kind: "write", library, files: 12 });
  });

  it("all done: explore", () => {
    expect(nextStep([library], snapshot({})).kind).toBe("explore");
  });

  it("idle but not finished: say it stopped, not that everything is done", () => {
    const step = nextStep([library], snapshot({ ml_state: "pending", untagged_count: 40 }));
    expect(step).toEqual({ kind: "stopped", names: ["Music"] });
  });
});
