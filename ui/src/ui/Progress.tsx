/**
 * A bar of done/total. When the total isn't known (`unknown`, or no total yet),
 * an indeterminate bar slides instead of showing an empty one.
 */
export function ProgressBar({
  done,
  total,
  unknown,
  label,
}: {
  done: number;
  total: number;
  unknown?: boolean;
  label?: string;
}) {
  if (unknown || total <= 0) {
    return (
      <div
        className="relative h-2 w-full overflow-hidden rounded-full bg-raised"
        role="progressbar"
        aria-busy="true"
        aria-label={label ?? "Working"}
      >
        {/* Sweeps three times, then rests as a static partial bar (styles.css). */}
        <div className="indeterminate-bar absolute inset-y-0 left-0 w-1/3 rounded-full bg-accent" />
      </div>
    );
  }
  const percent = Math.min(100, Math.round((done / total) * 100));
  return (
    <div
      className="h-2 w-full overflow-hidden rounded-full bg-raised"
      role="progressbar"
      aria-label={label ?? "Progress"}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={percent}
    >
      {/* Eases to the next value by clipping, not by resizing. */}
      <div
        className="h-full w-full bg-accent transition-[clip-path] duration-progress ease-standard"
        style={{ clipPath: `inset(0 ${100 - percent}% 0 0 round 999px)` }}
      />
    </div>
  );
}
