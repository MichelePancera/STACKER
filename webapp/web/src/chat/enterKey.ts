/*
 * What Enter does in the chat's message box (Michele, 2026-10-13: "Enter should send, not
 * the Send button only; changeable in Settings"). By default Enter sends and Shift+Enter
 * starts a new line; Settings → Display can make Enter a new line instead. Ctrl+Enter sends
 * either way. Kept in this browser, like the theme.
 */
import type { KeyboardEvent } from "react";

export const ENTER_SENDS_KEY = "stack-authoring.enter-sends";

/* True unless the person chose "Enter starts a new line" in Settings. */
export function enterSends(): boolean {
  try { return localStorage.getItem(ENTER_SENDS_KEY) !== "0"; } catch { return true; }
}

export function rememberEnterSends(sends: boolean): void {
  try { localStorage.setItem(ENTER_SENDS_KEY, sends ? "1" : "0"); } catch { /* this window only */ }
}

/* Whether this key press should send the message. Never mid-word in an input method (accents, Chinese, ...). */
export function isSendKey(e: KeyboardEvent): boolean {
  if (e.key !== "Enter" || e.nativeEvent.isComposing) return false;
  if (e.ctrlKey || e.metaKey) return true;
  return enterSends() && !e.shiftKey && !e.altKey;
}
