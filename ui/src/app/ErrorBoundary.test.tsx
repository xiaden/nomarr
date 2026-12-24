import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ErrorBoundary } from "./ErrorBoundary";

function Broken(): never {
  throw new Error("boom");
}

afterEach(cleanup);

describe("ErrorBoundary", () => {
  // Spec: 20261224-111054-a-page-part-that-fails-shows-a-reload-button
  // Proves: When part of the page cannot be drawn, it shows a message with a Reload button instead of a blank page.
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
