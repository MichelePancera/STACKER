/*
 * The chat in a window of its own (issue #18, Michele, 2026-10-14: "the chat window open in a
 * separate window just like preview"). The same chat moves there (shell/Keep.tsx), not a copy:
 * the text being typed, the place it was scrolled to and a running build stay. With two
 * screens, the agents can talk on one while the question or the editor changes on the other;
 * when an agent moves the screen (issue #6), it moves the app's window.
 *
 * While it is away, the page shows a line in its place with Bring it back (the dock's line
 * floats in a corner, so the page takes the whole width). Closing the window, or Back into the
 * app inside it, brings it back, open.
 */
import { useCallback } from "react";
import { Button } from "../components/ui";
import { useKeptWindows, type WindowSize } from "../shell/Keep";
import { useChat, type ComposeTo } from "./useChat";

/* The id every page keeps the chat under (the dock's and the AI author's column's <Keep>). */
export const CHAT_ID = "chat";
/* Narrower than the preview's: a chat column. */
const CHAT_WINDOW_SIZE: WindowSize = { width: 520, height: 900 };

/* The chat's own window while it is in one, else null. */
export function useChatWindow(): Window | null {
  return useKeptWindows()?.away[CHAT_ID] ?? null;
}

/* Opens the chat in its own window; the panel counts as open, so it comes back open. */
export function useOpenChatWindow(): () => boolean {
  const windows = useKeptWindows();
  const chat = useChat();
  return () => {
    if (!windows) return false;
    const opened = windows.open(CHAT_ID, CHAT_WINDOW_SIZE);
    if (opened && !chat.hostedByPage) chat.setPanelOpen(true);
    return opened;
  };
}

/* Brings the chat back from its own window, open. */
export function useBringChatBack(): () => void {
  const windows = useKeptWindows();
  const chat = useChat();
  return () => {
    windows?.bringBack(CHAT_ID);
    if (!chat.hostedByPage) chat.setPanelOpen(true);
  };
}

/*
 * Show the chat and put the cursor in its message box (useChat's compose), wherever it is:
 * in its own window, that window. The one way pages and the top bar send the person to type.
 * Answers compose's refusal in words (a live conversation about something else), else null.
 */
export function useCompose(): (to?: ComposeTo) => string | null {
  const chatWindow = useChatWindow();
  const { compose } = useChat();
  return useCallback((to?: ComposeTo) => {
    const refused = compose(to);
    if (!refused && chatWindow) focusChatWindow(chatWindow);
    return refused;
  }, [chatWindow, compose]);
}

/*
 * Puts the cursor in the first box `selector` finds, as soon as one is drawn and can take it: tries
 * every 100 ms for up to 10 s, then gives up. For a box that may not be there yet: the chat opening
 * from the rail, a chat still loading in a tab just opened, the chat moving beside the AI page (one
 * try at 60 ms lost the cursor in those, 2026-10-31). It stops, too, once the person is typing in
 * another field meanwhile: the cursor never jumps away from what they write. Returns the cancel, for
 * an effect's cleanup.
 */
export function focusWhenDrawn(selector: string): () => void {
  let tries = 0;
  const timer = window.setInterval(() => {
    const box = document.querySelector<HTMLTextAreaElement>(selector);
    const at = document.activeElement;
    const typingElsewhere = !!at && at !== box && (at.matches("input, textarea, select") || (at as HTMLElement).isContentEditable);
    if (!typingElsewhere) box?.focus();
    if (typingElsewhere || (box && document.activeElement === box) || ++tries >= 100) window.clearInterval(timer);
  }, 100);
  return () => window.clearInterval(timer);
}

/* Puts the person in the chat's window, the cursor in its message box. */
export function focusChatWindow(win: Window): void {
  win.focus();
  win.setTimeout(() => win.document.querySelector<HTMLTextAreaElement>("#composer")?.focus(), 60);
}

/* The line in the chat's place while it is in its own window. */
export function ChatAwayLine({ floating }: { floating?: boolean }) {
  const win = useChatWindow();
  const bringBack = useBringChatBack();
  return (
    <div className={floating ? "preview-away chat-away chat-away--floating" : "preview-away chat-away"} role="status">
      <span className="muted small">The chat is in its own window.</span>
      <div className="row-s">
        {win ? <Button kind="quiet" size="sm" icon="external" onClick={() => focusChatWindow(win)}>Go to it</Button> : null}
        <Button size="sm" icon="eye" onClick={bringBack} label="Bring the chat back">Bring it back</Button>
      </div>
    </div>
  );
}
