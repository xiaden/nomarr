import { useId } from "react";

/**
 * Nomarr's mark: a record with a bite taken out of it ("nom").
 *
 * Drawn in `currentColor`, so `text-accent` colours it. The bite and the
 * spindle hole are cut out with a mask, so it sits on any background. Icon
 * sizes leave out the groove ring, which only blurs below ~48 px; `grooves`
 * puts it back for large uses. The same geometry is in ui/src/brand/*.svg and
 * docs/assets/nomarr-mark.svg.
 */
export function NomarrMark({ className, grooves = false }: { className?: string; grooves?: boolean }) {
  const mask = `nomarr-mark-${useId().replace(/[^a-zA-Z0-9-]/g, "")}`;
  return (
    <svg viewBox="0 0 64 64" className={className} aria-hidden="true" focusable="false">
      <mask id={mask}>
        <rect width="64" height="64" fill="#fff" />
        <circle cx="50" cy="11" r="11" fill="#000" />
        <circle cx="60" cy="24" r="8" fill="#000" />
        <circle cx="37.5" cy="3.5" r="8" fill="#000" />
        <circle cx="32" cy="32" r={grooves ? 4.5 : 5.5} fill="#000" />
        {grooves && <circle cx="32" cy="32" r="17" fill="none" stroke="#000" strokeWidth="1.6" />}
      </mask>
      <circle cx="32" cy="32" r="27" fill="currentColor" mask={`url(#${mask})`} />
    </svg>
  );
}
