/*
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

export function applyTheme(theme: Theme = currentTheme()): void {
  if (theme === "system") document.documentElement.removeAttribute("data-theme");
  else document.documentElement.setAttribute("data-theme", theme);
}
