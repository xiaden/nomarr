import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { WriteModeConfirm } from "./WriteModeConfirm";

afterEach(cleanup);

describe("WriteModeConfirm", () => {
  // Spec: 20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-
  // Proves: Changing a library's write mode says what will be written and asks for confirmation;
  it("applies the new mode only after confirming, and not when cancelled", () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    const { rerender } = render(
      <WriteModeConfirm mode={undefined} library="Music" onConfirm={onConfirm} onCancel={onCancel} />,
    );
    expect(screen.queryByRole("alertdialog")).toBeNull();

    rerender(<WriteModeConfirm mode="full" library="Music" onConfirm={onConfirm} onCancel={onCancel} />);
    expect(screen.getByRole("alertdialog").textContent).toContain("Every score");
    expect(onConfirm).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Keep current mode" }));
    expect(onCancel).toHaveBeenCalled();
    expect(onConfirm).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Change mode" }));
    expect(onConfirm).toHaveBeenCalledWith("full");
  });
});
