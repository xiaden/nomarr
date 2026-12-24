import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ErrorBoundary } from "./ErrorBoundary";

function Broken(): never {
  throw new Error("boom");
}

afterEach(cleanup);

describe("ErrorBoundary", () => {
  // Spec: 20261221-101950-a-refused-or-failed-write-changes-nothing
  // Proves: No failure is silent.
  it("shows a reload message instead of a blank page when a child fails to render", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    render(
      <ErrorBoundary>
        <Broken />
      </ErrorBoundary>,
    );
    expect(screen.getByRole("alert").textContent).toContain("Reload");
    expect(screen.getByRole("button", { name: "Reload" })).toBeTruthy();
  });
});
