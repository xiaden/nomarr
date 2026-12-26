import { describe, expect, it } from "vitest";

import { unwrap } from "./api";

const refused = (error: unknown, status: number) => ({ error, response: { status } as Response });

describe("failure text", () => {
  // Spec: 20261226-060350-a-request-refused-because-the-library-is-busy-says-so-in-a-plain-sentenc
  // Proves: The user can only wait for the scan or tag write to end, so the page says that instead of an error number.
  it("says in a plain sentence that the library is busy, for every request", () => {
    expect(() => unwrap(refused({ detail: { code: "LIBRARY_OPERATION_CONFLICT", operation: "scan" } }, 409))).toThrow(
      /This library is busy/,
    );
  });

  // Spec: 20261225-230618-no-failure-is-silent
  // Proves: No failure is silent.
  it("keeps the server's own text, and names the status when there is none", () => {
    expect(() => unwrap(refused({ detail: "Library not found" }, 404))).toThrow("Library not found");
    expect(() => unwrap(refused({ detail: { code: "OTHER" } }, 500))).toThrow("Request failed (500)");
  });
});
