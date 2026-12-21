import { useEffect, useState } from "react";

/** True once `expiresAt` (Unix seconds) has passed. A timer flips it on time, so
 * the card says "Expired" without waiting for something else to re-render it. */
export function useExpired(expiresAt: number | undefined): boolean {
  const [expiredAt, setExpiredAt] = useState<number>();
  useEffect(() => {
    if (expiresAt === undefined) return;
    const timer = setTimeout(() => setExpiredAt(expiresAt), Math.max(0, expiresAt * 1000 - Date.now()));
    return () => clearTimeout(timer);
  }, [expiresAt]);
  return expiresAt !== undefined && expiredAt === expiresAt;
}
