import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { MapCanvas, type MapMode } from "./MapCanvas";

// jsdom draws nothing; the map skips drawing when it has no context, and these tests are about keys.
beforeEach(() => void vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null));
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function mount(mode: MapMode, handlers: { onArea?: (b: unknown) => void; onLine?: (l: unknown) => void } = {}) {
  render(
    <MapCanvas
      x={Float32Array.from([0.2, 0.8])}
      y={Float32Array.from([0.2, 0.8])}
      dots={{ codes: new Uint8Array(2), palette: ["#000000"], other: "#000000" }}
      selected={null}
      mode={mode}
      area={null}
      line={null}
      onHover={() => undefined}
      onPick={() => undefined}
      onArea={handlers.onArea ?? (() => undefined)}
      onLine={handlers.onLine ?? (() => undefined)}
    />,
  );
  return screen.getByRole("application");
}

// Spec: 20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map
describe("map keyboard", () => {
  it("draws an area with arrow keys and two presses of Enter", () => {
    const onArea = vi.fn();
    const map = mount("area", { onArea });
    map.focus();
    fireEvent.keyDown(map, { key: "Enter" });
    expect(onArea).toHaveBeenLastCalledWith(null);
    fireEvent.keyDown(map, { key: "ArrowRight" });
    fireEvent.keyDown(map, { key: "ArrowDown" });
    fireEvent.keyDown(map, { key: "Enter" });
    const box = onArea.mock.calls.at(-1)![0] as { left: number; top: number; right: number; bottom: number };
    expect(box.left).toBe(0.5);
    expect(box.top).toBe(0.5);
    expect(box.right).toBeGreaterThan(0.5);
    expect(box.bottom).toBeGreaterThan(0.5);
  });

  it("draws a line from a start to an end, and Escape clears it", () => {
    const onLine = vi.fn();
    const map = mount("line", { onLine });
    fireEvent.keyDown(map, { key: "Enter" });
    expect(onLine).toHaveBeenLastCalledWith({ from: [0.5, 0.5] });
    fireEvent.keyDown(map, { key: "ArrowLeft", shiftKey: true });
    fireEvent.keyDown(map, { key: "Enter" });
    const drawn = onLine.mock.calls.at(-1)![0] as { from: number[]; to: number[] };
    expect(drawn.from).toEqual([0.5, 0.5]);
    expect(drawn.to[0]).toBeLessThan(0.5);
    fireEvent.keyDown(map, { key: "Escape" });
    expect(onLine).toHaveBeenLastCalledWith(null);
  });

  it("describes its keys to a screen reader and takes no Enter in Look", () => {
    const onArea = vi.fn();
    const map = mount("look", { onArea });
    expect(document.getElementById(map.getAttribute("aria-describedby")!)!.textContent).toMatch(/Enter sets a corner/);
    fireEvent.keyDown(map, { key: "Enter" });
    expect(onArea).not.toHaveBeenCalled();
  });
});
