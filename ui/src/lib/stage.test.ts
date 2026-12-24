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

describe("scan stage line", () => {
  // Spec: 20261222-070920-while-a-scan-is-still-finding-files-its-count-of-audio-files-found-so-fa
  // Proves: The Pipeline stage line reads 'Finding your files… N found' with an indeterminate bar until files are being checked, then 'X of Y files checked' with a determinate bar.
  it("counts files found while the walk runs, then files checked", () => {
    expect(describeLibrary(library, scanning(0, 0))).toMatchObject({
      detail: "Finding your files…",
      progress: { unknown: true },
    });
    expect(describeLibrary(library, scanning(12345, 0))).toMatchObject({
      detail: "Finding your files… 12,345 found",
      progress: { unknown: true },
    });
    expect(describeLibrary(library, scanning(46464, 1200))).toMatchObject({
      detail: "1,200 of 46,464 files checked",
      progress: { done: 1200, total: 46464 },
    });
  });
});

describe("failed calibration", () => {
  // a failed step is never shown as "waiting". Spec:
  // 20261222-070920-while-a-scan-is-still-finding-files-its-count-of-audio-files-found-so-fa
  // Spec: 20261222-070920-while-a-scan-is-still-finding-files-its-count-of-audio-files-found-so-fa
  it("says calibration failed and why instead of waiting for the next step", () => {
    const status = scanning(0, 0);
    status.pipeline = { ...status.pipeline!, scan_state: "scanned", calibration_state: "none" };
    const snapshot = {
      libraries: [status],
      calibration: {
        generating: false,
        generation_error: "Not enough songs",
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
