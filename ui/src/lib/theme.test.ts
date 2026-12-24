import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

import { THEMES } from "./theme";

const css = readFileSync(resolve(process.cwd(), "src/styles.css"), "utf8");

/** Token values of one theme block, from styles.css. */
function tokens(theme: string): Record<string, string> {
  const block = css.match(new RegExp(`\\[data-theme="${theme}"\\]\\s*\\{([^}]*)\\}`))?.[1];
  if (!block) throw new Error(`no [data-theme="${theme}"] block in styles.css`);
  return Object.fromEntries([...block.matchAll(/--([\w-]+):\s*([^;]+);/g)].map((m) => [m[1], m[2].trim()]));
}

type Rgb = [number, number, number];
const rgb = (hex: string): Rgb => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255) as Rgb;
const channel = (c: number) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const luminance = ([r, g, b]: Rgb) => 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
const over = (fg: Rgb, bg: Rgb, alpha: number): Rgb => fg.map((c, i) => c * alpha + bg[i] * (1 - alpha)) as Rgb;
function ratio(a: Rgb, b: Rgb): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const BACKGROUNDS = ["bg", "surface", "raised"] as const;
const TEXTS = ["text", "muted", "faint", "accent", "calm", "alert"] as const;

describe.each(THEMES.map((theme) => theme.id))("theme %s", (id) => {
  const t = tokens(id);
  const c = (name: string) => rgb(t[name]);

  // Spec: 20261224-111040-text-and-control-edges-in-the-ui-meet-wcag-contrast
  // Proves: text has a contrast of at least 4.5:1 against each background it is used on
  it.each(TEXTS.flatMap((text) => BACKGROUNDS.map((bg) => [text, bg] as const)))(
    "%s text on %s is at least 4.5:1",
    (text, bg) => {
      expect(ratio(c(text), c(bg))).toBeGreaterThanOrEqual(4.5);
    },
  );

  // Spec: 20261224-111040-text-and-control-edges-in-the-ui-meet-wcag-contrast
  // Proves: text has a contrast of at least 4.5:1 against each background it is used on
  it("the label on a solid accent button is at least 4.5:1", () => {
    expect(ratio(c("accent-ink"), c("accent"))).toBeGreaterThanOrEqual(4.5);
  });

  // Spec: 20261224-111040-text-and-control-edges-in-the-ui-meet-wcag-contrast
  // Proves: text has a contrast of at least 4.5:1 against each background it is used on
  it("accent and alert text on their own 10% tint (chips, danger buttons) is at least 4.5:1 over bg and surface", () => {
    for (const name of ["accent", "alert"]) {
      for (const bg of ["bg", "surface"]) {
        expect(ratio(c(name), over(c(name), c(bg), 0.1))).toBeGreaterThanOrEqual(4.5);
      }
    }
  });

  // Spec: 20261224-111040-text-and-control-edges-in-the-ui-meet-wcag-contrast
  // Proves: the edges of controls at least 3:1
  it("component edges (inputs, checkboxes, switch track) are at least 3:1 against every background", () => {
    for (const bg of BACKGROUNDS) expect(ratio(c("edge"), c(bg))).toBeGreaterThanOrEqual(3);
  });
});

describe("motion tokens", () => {
  // Spec: 20261224-111040-the-ui-holds-still-for-people-who-ask-for-less-motion
  // Proves: The durations of all interface animations come from shared values, which shrink to almost nothing when the system asks for reduced motion.
  it("define durations and easings, and shrink the durations for reduced motion", () => {
    for (const name of ["fast", "base", "slow"]) expect(css).toMatch(new RegExp(`--motion-${name}: \\d+ms;`));
    for (const name of ["standard", "enter", "exit"]) expect(css).toContain(`--motion-ease-${name}:`);
    const reduced = css.match(/prefers-reduced-motion: reduce\) \{\s*:root \{([^}]*)\}/)?.[1] ?? "";
    expect(reduced).toMatch(/--motion-fast: 1ms/);
    expect(reduced).toMatch(/--motion-base: 1ms/);
    expect(reduced).toMatch(/--motion-slow: 1ms/);
  });
});

describe("motion rules", () => {
  // Spec: 20261224-111054-no-interface-animation-repeats-forever
  // Proves: An animation in the interface ends by itself, also when it shows progress of unknown length.
  it("no animation in styles.css repeats forever, and the unknown-total bar sweeps three times", () => {
    expect(css).not.toMatch(/\binfinite\b/);
    expect(css).toMatch(/\.indeterminate-bar\s*\{[^}]*animation:[^;]*\s3;/);
  });
});
