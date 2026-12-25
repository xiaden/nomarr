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
      tag_write_state: "written",
      untagged_count: 0,
      pending_write_count: 0,
      write_outcome: null,
      library_auto_write: true,
      file_write_mode: "minimal",
    },
    scan: { status: "in_progress", files_found, files_processed, error: null },
  };
}

describe("moods that could not be decided", () => {
  // Spec: 20261224-131634-a-calibration-ends-applied-to-every-waiting-song-or-is-shown-as-failed
  // Proves: A song that cannot be decided stays waiting, and Home shows that with the reason
  it("says the moods could not be updated and why instead of waiting for the next step", () => {
    const status = scanning(0, 0);
    status.pipeline = { ...status.pipeline!, scan_state: "scanned" };
    const snapshot = {
      libraries: [status],
      calibration: {
        error: "2 songs have no stored scores",
        applying: false,
        apply_progress: { done: 0, total: 0 },
      },
    };
    expect(describeLibrary(library, status, snapshot)).toMatchObject({
      headline: "Moods could not be updated",
      detail: "2 songs have no stored scores",
      busy: false,
    });
  });
});
