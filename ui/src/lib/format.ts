/** Every count shown to a person goes through here, so all of them get thousands separators. */
export function formatCount(value: number | null | undefined): string {
  return (value ?? 0).toLocaleString();
}

/** A duration in seconds as m:ss. */
export function clock(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return "0:00";
  const whole = Math.floor(seconds);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

/** A unix timestamp as the local time of day. */
export function timeOfDay(unixSeconds: number): string {
  return new Date(unixSeconds * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

/** A cut-off or score with up to three decimals and no trailing zeros (0.7346, 0.75, 1). */
export function cutoffText(value: number): string {
  return String(Number(value.toFixed(3)));
}

/** A count with its noun: "1 file", "2 files". */
export function plural(count: number, word: string): string {
  return `${formatCount(count)} ${word}${count === 1 ? "" : "s"}`;
}
