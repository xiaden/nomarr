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
  // Spec: 20261224-111040-a-destructive-curate-change-is-sent-only-when-its-undo-window-closes
  // Proves: Undo means it is never sent.
  it("Undo brings the row back and never sends the request", () => {
    mount();
    fireEvent.click(screen.getByText("Remove"));
    fireEvent.click(screen.getByText("Undo"));
    act(() => void vi.advanceTimersByTime(UNDO_WINDOW_MS + 1));
    expect(screen.getByText("Remove")).toBeTruthy();
    expect(run).not.toHaveBeenCalled();
  });

  // Spec: 20261224-111040-a-destructive-curate-change-is-sent-only-when-its-undo-window-closes
  // Proves: The row leaves the list at once, but the change is sent only when the undo window closes.
  it("sends the request when the window closes, and the row stays hidden", () => {
    mount();
    fireEvent.click(screen.getByText("Remove"));
    act(() => void vi.advanceTimersByTime(UNDO_WINDOW_MS + 1));
    expect(run).toHaveBeenCalledTimes(1);
    expect(screen.getByText("gone")).toBeTruthy();
    expect(screen.queryByText("Undo")).toBeNull();
  });

  // Spec: 20261224-111040-a-destructive-curate-change-is-sent-only-when-its-undo-window-closes
  // Proves: Leaving Curate while a change waits sends it.
  it("sends a waiting request when you leave Curate instead of dropping it", () => {
    const view = mount();
    fireEvent.click(screen.getByText("Remove"));
    view.unmount();
    expect(run).toHaveBeenCalledTimes(1);
  });

  // Spec: 20261222-034755-the-ui-shows-only-the-result-for-the-current-inputs
  // Proves: real errors are shown
  it("brings the row back and says why when the request fails", async () => {
    run.mockRejectedValueOnce(new Error("Server said no"));
    mount();
    fireEvent.click(screen.getByText("Remove"));
    await act(async () => void vi.advanceTimersByTime(UNDO_WINDOW_MS + 1));
    expect(screen.getByText("Remove")).toBeTruthy();
    expect(screen.getByText(/Server said no/)).toBeTruthy();
  });

  // Spec: 20261226-060352-a-row-that-comes-back-to-its-list-after-its-change-was-sent-is-shown-aga
  // Proves: Its row stays hidden only until the lists have been read again.
  it("shows a row again that comes back after its request, but not while the lists refresh", async () => {
    let finish: () => void = () => undefined;
    const slow = vi.fn(() => new Promise<void>((resolve) => (finish = resolve)));
    function Again() {
      const undo = useUndo();
      if (undo.isGone("row")) return <p>gone</p>;
      return (
        <button type="button" onClick={() => undo.schedule("row", "Rejected", slow, true)}>
          Remove
        </button>
      );
    }
    render(
      <UndoProvider>
        <Again />
      </UndoProvider>,
    );
    fireEvent.click(screen.getByText("Remove"));
    await act(async () => void vi.advanceTimersByTime(UNDO_WINDOW_MS + 1));
    expect(screen.getByText("gone")).toBeTruthy();
    await act(async () => finish());
    expect(screen.getByText("Remove")).toBeTruthy();
  });
});
