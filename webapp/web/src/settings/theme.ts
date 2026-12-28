/*
 * How the app looks: the theme and the size of its text (2026-12-28: a blind tester looked for it).
 * Light, dark, or as Windows is set (Settings → Display). Kept in this window's
 * storage and applied before the first page shows (main.tsx). The tokens follow
 * data-theme on <html> (styles/tokens.css).
 */
export type Theme = "system" | "light" | "dark";
export const THEME_KEY = "stack-authoring.theme";

export function currentTheme(): Theme {
  try {
    const t = localStorage.getItem(THEME_KEY);
    return t === "light" || t === "dark" ? t : "system";
  } catch {
    return "system";
  }
}

/* The text's size, a percentage of the browser's own: every size in styles/ is in rem, so all of it follows. */
export const TEXT_SIZES: readonly (readonly [string, string])[] = [["100", "Normal"], ["112.5", "Large"], ["125", "Larger"]];
const TEXT_KEY = "stack-authoring.text-size";

export function currentTextSize(): string {
  try {
    const kept = localStorage.getItem(TEXT_KEY) ?? "";
    return TEXT_SIZES.some(([size]) => size === kept) ? kept : "100";
  } catch {
    return "100";
  }
}

export function chooseTextSize(size: string): void {
  try { localStorage.setItem(TEXT_KEY, size); } catch { /* this window only */ }
  applyTextSize(size);
}

export function applyTextSize(size: string = currentTextSize()): void {
  document.documentElement.style.fontSize = size === "100" ? "" : `${size}%`;
}

export function applyTheme(theme: Theme = currentTheme()): void {
  if (theme === "system") document.documentElement.removeAttribute("data-theme");
  else document.documentElement.setAttribute("data-theme", theme);
}
