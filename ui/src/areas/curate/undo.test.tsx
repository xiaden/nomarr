import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { UNDO_WINDOW_MS, UndoProvider, useUndo } from "./undo";

const run = vi.fn(async () => undefined);

function Row() {
  const undo = useUndo();
  if (undo.isGone("row")) return <p>gone</p>;
  return (
    <button type="button" onClick={() => undo.schedule("row", "Removed Rock from 3 songs", run)}>
      Remove
    </button>
  );
}

function mount() {
  return render(
    <UndoProvider>
      <Row />
    </UndoProvider>,
  );
}

beforeEach(() => {
  vi.useFakeTimers();
  run.mockClear();
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

// The row hides at once; the request waits out the undo window.
describe("Curate undo window", () => {
  it("hides the row at once and sends nothing while the window is open", () => {
    mount();
    fireEvent.click(screen.getByText("Remove"));
    expect(screen.getByText("gone")).toBeTruthy();
    expect(screen.getByText("Removed Rock from 3 songs")).toBeTruthy();
    expect(run).not.toHaveBeenCalled();
  });

  it("Undo brings the row back and never sends the request", () => {
    mount();
    fireEvent.click(screen.getByText("Remove"));
    fireEvent.click(screen.getByText("Undo"));
    act(() => void vi.advanceTimersByTime(UNDO_WINDOW_MS + 1));
    expect(screen.getByText("Remove")).toBeTruthy();
    expect(run).not.toHaveBeenCalled();
  });

  it("sends the request when the window closes, and the row stays hidden", () => {
    mount();
    fireEvent.click(screen.getByText("Remove"));
    act(() => void vi.advanceTimersByTime(UNDO_WINDOW_MS + 1));
    expect(run).toHaveBeenCalledTimes(1);
    expect(screen.getByText("gone")).toBeTruthy();
    expect(screen.queryByText("Undo")).toBeNull();
  });

  it("sends a waiting request when you leave Curate instead of dropping it", () => {
    const view = mount();
    fireEvent.click(screen.getByText("Remove"));
    view.unmount();
    expect(run).toHaveBeenCalledTimes(1);
  });

  it("brings the row back and says why when the request fails", async () => {
    run.mockRejectedValueOnce(new Error("Server said no"));
    mount();
    fireEvent.click(screen.getByText("Remove"));
    await act(async () => void vi.advanceTimersByTime(UNDO_WINDOW_MS + 1));
    expect(screen.getByText("Remove")).toBeTruthy();
    expect(screen.getByText(/Server said no/)).toBeTruthy();
  });
});
