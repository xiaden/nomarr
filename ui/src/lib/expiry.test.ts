import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useExpired } from "./expiry";

describe("useExpired", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-21T00:00:00Z"));
  });
  afterEach(() => vi.useRealTimers());

  // Spec: 20261221-011205-the-navidrome-page-creates-plugin-enrolment-codes-and-signs-out-plugins
  it("flips to expired when the code's time runs out, and resets for a new code", () => {
    const now = Date.now() / 1000;
    const { result, rerender } = renderHook(({ at }) => useExpired(at), { initialProps: { at: now + 60 } });
    expect(result.current).toBe(false);

    act(() => vi.advanceTimersByTime(60_000));
    expect(result.current).toBe(true);

    rerender({ at: now + 600 });
    expect(result.current).toBe(false);
  });

  it("is never expired without a code", () => {
    const { result } = renderHook(() => useExpired(undefined));
    expect(result.current).toBe(false);
  });
});
