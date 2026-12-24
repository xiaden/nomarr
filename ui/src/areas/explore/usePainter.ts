import { useCallback, useState } from "react";

import { type DotPainter, createPainter } from "./mapPaint";

/**
 * The painter of a canvas, and the ref that gives it one. A phone may take the graphics memory away while the page is
 * in the background; when it comes back there is a new painter, so whatever draws with it draws again.
 */
export function usePainter(): [DotPainter | null, (canvas: HTMLCanvasElement | null) => (() => void) | undefined] {
  const [painter, setPainter] = useState<DotPainter | null>(null);
  const attach = useCallback((canvas: HTMLCanvasElement | null) => {
    if (!canvas) return undefined;
    let current = createPainter(canvas);
    setPainter(current);
    const lost = (event: Event) => {
      event.preventDefault(); // without this the browser never gives it back
      setPainter(null);
    };
    const restored = () => {
      current = createPainter(canvas);
      setPainter(current);
    };
    canvas.addEventListener("webglcontextlost", lost);
    canvas.addEventListener("webglcontextrestored", restored);
    return () => {
      canvas.removeEventListener("webglcontextlost", lost);
      canvas.removeEventListener("webglcontextrestored", restored);
      current?.dispose();
      setPainter(null);
    };
  }, []);
  return [painter, attach];
}
