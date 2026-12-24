import { describe, expect, it } from "vitest";

import type { Library } from "./libraries";
import { describeLibrary } from "./stage";
import type { LibraryStatus } from "./status";

const library = { file_write_mode: "minimal", file_count: 46464 } as Library;

function scanning(files_found: number, files_processed: number): LibraryStatus {
  return {
    library_uuid: "u",
    name: "Music",
    pipeline: {
      scan_state: "scanning",
      ml_state: "ML_processed",
      calibration_state: "calibrated",
      tag_write_state: "written",
      untagged_count: 0,
      uncalibrated_count: 0,
      pending_write_count: 0,
      write_outcome: null,
      library_auto_write: true,
      file_write_mode: "minimal",
    },
    scan: { status: "in_progress", files_found, files_processed, error: null },
  };
}

describe("failed calibration", () => {
  // Spec: 20261224-131634-a-calibration-ends-applied-to-every-waiting-song-or-is-shown-as-failed
  // Proves: Home shows it as failed with the reason
  it("says calibration failed and why instead of waiting for the next step", () => {
    const status = scanning(0, 0);
    status.pipeline = { ...status.pipeline!, scan_state: "scanned", calibration_state: "none" };
    const snapshot = {
      libraries: [status],
      calibration: {
        generating: false,
        error: "Not enough songs",
        applying: false,
        apply_progress: { done: 0, total: 0 },
      },
    };
    expect(describeLibrary(library, status, snapshot)).toMatchObject({
      headline: "Calibration failed",
      detail: "Not enough songs",
      busy: false,
    });
  });
});
