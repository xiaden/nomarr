import { useEffect } from "react";

/** The page to show again when the list shrank under it: the last page that still has rows. */
export function useLastPageIfPast(
  page: number,
  setPage: (page: number) => void,
  total: number | undefined,
  size: number,
) {
  useEffect(() => {
    if (total !== undefined && page > 0 && page * size >= total) setPage(Math.max(0, Math.ceil(total / size) - 1));
  }, [page, setPage, total, size]);
}
