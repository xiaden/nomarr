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
