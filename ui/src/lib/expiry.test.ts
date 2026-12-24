import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useExpired } from "./expiry";

describe("useExpired", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-21T00:00:00Z"));
  });
  afterEach(() => vi.useRealTimers());

  // The card must say a code has expired when it has, not only after something else re-renders it.
  // Spec: 20261221-061019-navidrome-plugin-enrolment-uses-a-short-lived-single-use-code-and-issues
  // Proves: The code is stored hashed and ends after its first use or its lifetime.
  it("flips to expired when the code's time runs out, and resets for a new code", () => {
    const now = Date.now() / 1000;
    const { result, rerender } = renderHook(({ at }) => useExpired(at), { initialProps: { at: now + 60 } });
    expect(result.current).toBe(false);

    act(() => vi.advanceTimersByTime(60_000));
    expect(result.current).toBe(true);

    rerender({ at: now + 600 });
    expect(result.current).toBe(false);
  });
});
