import { act, renderHook } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { useLastPageIfPast } from "./paging";

function usePaged(initial: number, firstTotal: number) {
  const [page, setPage] = useState(initial);
  const [total, setTotal] = useState<number | undefined>(firstTotal);
  useLastPageIfPast(page, setPage, total, 50);
  return { page, setTotal };
}

describe("page past the end", () => {
  // Spec: 20261226-060352-a-list-that-got-shorter-than-the-page-shown-goes-back-to-its-last-page
  // Proves: Removing the last songs of the last page would otherwise leave an empty page that says nothing is left.
  it("goes back to the last page that has rows when the list shrinks under it", () => {
    const view = renderHook(() => usePaged(1, 51));
    expect(view.result.current.page).toBe(1);
    act(() => view.result.current.setTotal(50));
    expect(view.result.current.page).toBe(0);
  });

  // Spec: 20261226-060352-a-list-that-got-shorter-than-the-page-shown-goes-back-to-its-last-page
  // Proves: Removing the last songs of the last page would otherwise leave an empty page that says nothing is left.
  it("keeps a page that still has rows, and waits for the first answer", () => {
    const view = renderHook(() => usePaged(2, 101));
    expect(view.result.current.page).toBe(2);
    act(() => view.result.current.setTotal(undefined));
    expect(view.result.current.page).toBe(2);
    act(() => view.result.current.setTotal(120));
    expect(view.result.current.page).toBe(2);
    act(() => view.result.current.setTotal(100));
    expect(view.result.current.page).toBe(1);
  });
});
