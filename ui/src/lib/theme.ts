import { useEffect, useState } from "react";

/** Themes defined in styles.css as [data-theme="id"] blocks. The first is the default. */
export const THEMES = [
  { id: "dark", label: "Dark" },
  { id: "light", label: "Light" },
] as const;

export type ThemeId = (typeof THEMES)[number]["id"];

const KEY = "nomarr_theme";

function read(): ThemeId {
  try {
    const stored = localStorage.getItem(KEY);
    return THEMES.find((theme) => theme.id === stored)?.id ?? THEMES[0].id;
  } catch {
    return THEMES[0].id;
  }
}

/** Apply the stored theme before first paint. */
export function applyStoredTheme(): void {
  document.documentElement.dataset.theme = read();
}

/** Current theme id, and a setter. Per device, so it lives in the browser rather than with the account. */
export function useTheme(): [ThemeId, (id: ThemeId) => void] {
  const [theme, setTheme] = useState<ThemeId>(read);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    window.dispatchEvent(new Event("nomarr-theme"));
    try {
      localStorage.setItem(KEY, theme);
    } catch {
      /* storage unavailable: the theme just isn't remembered */
    }
  }, [theme]);
  return [theme, setTheme];
}

/** Re-renders when the theme changes, so SVG colours read from CSS variables stay current. */
export function useThemeVersion(): ThemeId {
  const [theme, setTheme] = useState<ThemeId>(() => (document.documentElement.dataset.theme as ThemeId) ?? "dark");
  useEffect(() => {
    const on = () => setTheme(document.documentElement.dataset.theme as ThemeId);
    window.addEventListener("nomarr-theme", on);
    return () => window.removeEventListener("nomarr-theme", on);
  }, []);
  return theme;
}
