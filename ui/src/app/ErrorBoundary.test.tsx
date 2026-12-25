import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ErrorBoundary } from "./ErrorBoundary";

function Broken(): never {
  throw new Error("boom");
}

afterEach(cleanup);

describe("ErrorBoundary", () => {
  // Spec: 20261225-230618-no-failure-is-silent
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
