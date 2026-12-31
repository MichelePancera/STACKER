/*
 * Parts of a page that outlive the page (Michele, 2026-10-13: "the preview reloads when I
 * click Edit instead of staying the same"). The student preview is the first; the chat with
 * the agents, which will travel from page to page (issue #6), is meant to be the next.
 *
 * A page puts <Keep id="..."> where the part goes. The part itself is drawn by the shell,
 * inside a box of its own, and that box is moved into whichever page shows the part now:
 * going from a question to its editor moves the same preview, still loaded, with its variant,
 * the answers typed into it and its typeset maths. While no page shows it, the box waits
 * off screen, still alive, until a page shows it again (the preview's Hide, then Show).
 *
 * WHY moveBefore: moving an iframe with appendChild unloads it and loads it again;
 * Element.moveBefore (Chrome 133+, so the desktop app's Electron) moves it as it is. A
 * browser without it falls back to appendChild: the part reloads, as it did before this file.
 *
 * One page at a time shows a given id; the part takes the props of the page that drew it last.
 *
 * A WINDOW OF ITS OWN (Michele, 2026-10-14: "the preview openable in a separate window"). A
 * part can move into a window of its own (public/preview/window.html, same origin). It is the
 * same part, so it keeps following the page that draws it (the editor's unsaved edits), and
 * while the app shows a page without it, it keeps showing the last one drawn, named in the
 * window's title. The page keeps its <Keep>, now an empty slot; the part comes back there when
 * its window closes, or on bringBack. Moving to another document loads a frame again once:
 * moveBefore only moves within one document. The window gets this page's stylesheets and
 * theme, kept in step.
 *
 * The chat is the second part with a window of its own (issue #18, Michele, 2026-10-14). Both
 * use the same window page, each its own window (named kept-<id>), sized for what it holds.
 * The part's code still runs in the app's window: anything in it that listens to `document`
 * must use its element's ownerDocument instead (components/ui.tsx's MenuButton and Dialog).
 */
import { createContext, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal, flushSync } from "react-dom";

interface Keeper {
  /* The part as the page showing it draws it now. */
  draw(id: string, part: ReactNode): void;
  /* Move the part's box into `slot`, or back off screen when `slot` stops showing it. */
  show(id: string, slot: HTMLElement): void;
  hide(id: string, slot: HTMLElement): void;
  /* What the part's own window is called (the question it shows). */
  title(id: string, title: string): void;
  /* Draw the part off screen before any page shows it, if none has drawn it yet (KeepWarm). */
  warm(id: string, part: ReactNode): void;
}

/* The parts in windows of their own, and the way in and out. */
export interface KeptWindows {
  away: Record<string, Window>;
  /* Moves the part into a window of its own (`size` in pixels, else the preview's); false when no window could be opened. */
  open(id: string, size?: WindowSize): boolean;
  bringBack(id: string): void;
}

const KeeperContext = createContext<Keeper | null>(null);
const WindowsContext = createContext<KeptWindows | null>(null);
const OwnWindowContext = createContext<Window | null>(null);

/* The page a part's own window opens; the part goes into its #kept-window. One page for every
   part (the desktop shell allows exactly this one, desktop/src/rules.js), under /preview/ because
   its relay (window.js) is the preview's. */
export const KEPT_WINDOW_PAGE = "/preview/window.html";

export interface WindowSize { width: number; height: number }
const PREVIEW_SIZE: WindowSize = { width: 760, height: 900 };

type Movable = HTMLElement & { moveBefore?: (node: Node, child: Node | null) => void };

/* Moves `box` to the end of `into`, keeping a frame inside it loaded where the browser can. */
function move(box: HTMLElement, into: Movable) {
  if (box.parentElement === into) return;
  if (typeof into.moveBefore === "function" && box.isConnected && into.isConnected) {
    try { into.moveBefore(box, null); return; } catch { /* not movable here (another document): append instead */ }
  }
  into.appendChild(box);
}

/*
 * Opens the app's window page as `name` and hands over the place in it, dressed as this page, once it has loaded.
 * False when no window could be opened.
 */
export function openOwnPage(name: string, size: WindowSize, ready: (win: Window, into: HTMLElement) => void): boolean {
  const win = window.open(KEPT_WINDOW_PAGE, `kept-${name}`, `popup,width=${size.width},height=${size.height}`);
  if (!win) return false;
  // The window starts on a blank page, then loads ours: wait for ours, then move in.
  let settled = false;
  const settle = () => {
    if (settled) return;
    if (win.closed) { settled = true; clearInterval(waiting); return; }
    const into = win.document.getElementById("kept-window");
    if (!into || win.document.readyState === "loading") return;
    settled = true;
    clearInterval(waiting);
    dress(win.document);
    win.document.getElementById("kept-window-empty")?.remove();
    into.dataset.part = name;   // its styles (app.css)
    ready(win, into);
  };
  const waiting = setInterval(settle, 100);
  win.addEventListener("load", settle);
  settle();
  return true;
}

/* Keeps these windows dressed as this page (Vite adds and changes stylesheets while developing; the theme), and closes them with it. */
export function keepDressed(wins: Window[]): () => void {
  const redress = () => wins.forEach((w) => { if (!w.closed) dress(w.document); });
  const watch = new MutationObserver(redress);
  watch.observe(document.head, { childList: true, subtree: true, characterData: true });
  watch.observe(document.documentElement, { attributes: true });
  const closeAll = () => wins.forEach((w) => w.close());
  window.addEventListener("pagehide", closeAll);
  return () => { watch.disconnect(); window.removeEventListener("pagehide", closeAll); };
}

export function KeepProvider({ children }: { children: ReactNode }) {
  const [parts, setParts] = useState<Record<string, { part: ReactNode; box: HTMLElement }>>({});
  const [away, setAway] = useState<Record<string, Window>>({});
  const parking = useRef<HTMLDivElement>(null);
  const { keeper, windows } = useMemo(() => {
    const boxes = new Map<string, HTMLElement>();
    // Every slot showing a part, in the order they asked: the last one holds it. Two can ask at once
    // (the dock and the AI page's column, when the chat comes from the rail, 2026-10-31): when the
    // one holding it goes, the part goes back to the one before, not to the parking, where it was
    // lost off screen while the page said "Answer in the chat beside this page".
    const slots = new Map<string, HTMLElement[]>();
    const titles = new Map<string, string>();
    const opened = new Map<string, Window>();
    const boxFor = (id: string) => {
      let box = boxes.get(id);
      if (!box) {
        box = document.createElement("div");
        box.className = "kept";
        box.dataset.kept = id;
        boxes.set(id, box);
      }
      return box;
    };
    const keeper: Keeper = {
      draw: (id, part) => {
        const box = boxFor(id);
        setParts((all) => (all[id]?.part === part ? all : { ...all, [id]: { part, box } }));
      },
      // While the part is in its own window, a page's slot is only noted: the part comes back there.
      show: (id, slot) => {
        slots.set(id, [...(slots.get(id) ?? []).filter((s) => s !== slot), slot]);
        if (!opened.has(id)) move(boxFor(id), slot);
      },
      hide: (id, slot) => {
        const left = (slots.get(id) ?? []).filter((s) => s !== slot);
        if (left.length) slots.set(id, left); else slots.delete(id);
        const box = boxes.get(id);
        const back = left[left.length - 1] ?? parking.current;
        if (box && box.parentElement === slot && back) move(box, back);
      },
      title: (id, title) => {
        titles.set(id, title);
        const win = opened.get(id);
        if (win && !win.closed) win.document.title = title;
      },
      warm: (id, part) => {
        const box = boxFor(id);
        setParts((all) => (all[id] ? all : { ...all, [id]: { part, box } }));
        // A box no page has shown yet isn't in the document, and a frame there wouldn't load.
        if (!box.isConnected && parking.current) move(box, parking.current);
      },
    };
    // `from`: only if the part is still in that window. A closed window's own watchers pass it,
    // so a late one can't close the part's next window (reopened within half a second, a
    // browser test found it: the old window's check closed the new one).
    const bringBack = (id: string, from?: Window) => {
      const win = opened.get(id);
      if (!win || (from && win !== from)) return;
      opened.delete(id);
      setAway((all) => { const rest = { ...all }; delete rest[id]; return rest; });
      const home = slots.get(id)?.at(-1) ?? parking.current;
      if (home) move(boxFor(id), home);
      if (!win.closed) win.close();
    };
    const open = (id: string, size: WindowSize = PREVIEW_SIZE) => {
      const already = opened.get(id);
      if (already && !already.closed) { already.focus(); return true; }
      return openOwnPage(id, size, (win, into) => {
        win.document.title = titles.get(id) ?? win.document.title;
        // The name a screen reader reads.
        into.setAttribute("aria-label", win.document.title);
        // The part learns its window before its box moves there: a frame inside it loads again
        // in that window and speaks to it at once (StudentPreview listens there).
        opened.set(id, win);
        flushSync(() => setAway((all) => ({ ...all, [id]: win })));
        move(boxFor(id), into);
        win.addEventListener("pagehide", () => bringBack(id, win));
        const closing = setInterval(() => { if (win.closed || opened.get(id) !== win) { clearInterval(closing); bringBack(id, win); } }, 500);
      });
    };
    return { keeper, windows: { open, bringBack: (id: string) => bringBack(id) } };
  }, []);

  useLayoutEffect(() => {
    const wins = Object.values(away);
    return wins.length ? keepDressed(wins) : undefined;
  }, [away]);

  const windowsValue = useMemo<KeptWindows>(() => ({ away, ...windows }), [away, windows]);
  return (
    <KeeperContext.Provider value={keeper}>
      <WindowsContext.Provider value={windowsValue}>
        {children}
        {/* Off screen but laid out (not display:none): a parked preview can still typeset its maths at the right size. */}
        <div ref={parking} className="kept-parking" aria-hidden="true" inert />
        {Object.entries(parts).map(([id, { part, box }]) => createPortal(
          <OwnWindowContext.Provider value={away[id] ?? null}>{part}</OwnWindowContext.Provider>, box, id))}
      </WindowsContext.Provider>
    </KeeperContext.Provider>
  );
}

/* Gives `doc` this page's stylesheets and the attributes of its <html> (the theme). */
function dress(doc: Document) {
  doc.head.querySelectorAll("[data-kept-copy]").forEach((n) => n.remove());
  document.head.querySelectorAll('style, link[rel="stylesheet"]').forEach((n) => {
    const copy = n.cloneNode(true) as HTMLElement;
    copy.dataset.keptCopy = "";
    doc.head.appendChild(copy);
  });
  const from = document.documentElement;
  const to = doc.documentElement;
  for (const a of Array.from(to.attributes)) if (!from.hasAttribute(a.name)) to.removeAttribute(a.name);
  for (const a of Array.from(from.attributes)) to.setAttribute(a.name, a.value);
}

/* The parts in windows of their own, and opening and closing them; null outside a KeepProvider. */
export function useKeptWindows(): KeptWindows | null {
  return useContext(WindowsContext);
}

/* Inside a kept part: the window of its own it is in now, or null while it is on a page. */
export function useOwnWindow(): Window | null {
  return useContext(OwnWindowContext);
}

/*
 * A part drawn before any page shows it, waiting off screen; the first page that shows it takes it
 * over, the same part still loaded (the same component in the same place: React keeps it). Draws
 * nothing on the page. The student preview's frame loads and warms MathJax this way while the app
 * starts (2026-11-11: the first question after a start waited 2-3 s for it). In an effect, not a
 * layout effect: the parking exists by then.
 */
export function KeepWarm({ id, children }: { id: string; children: ReactNode }) {
  const keeper = useContext(KeeperContext);
  // Once: a page drawing the part later hands it its own props.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { keeper?.warm(id, children); }, [keeper, id]);
  return null;
}

/* Where a kept part shows on this page. Outside a KeepProvider it simply draws the part here. */
export function Keep({ id, className, title, children }: { id: string; className?: string; title?: string; children: ReactNode }) {
  const keeper = useContext(KeeperContext);
  const slot = useRef<HTMLDivElement>(null);
  // Every render of the page hands the part its new props.
  useLayoutEffect(() => { keeper?.draw(id, children); });
  useLayoutEffect(() => { if (title) keeper?.title(id, title); }, [keeper, id, title]);
  useLayoutEffect(() => {
    const el = slot.current;
    if (!keeper || !el) return;
    keeper.show(id, el);
    return () => keeper.hide(id, el);
  }, [keeper, id]);
  if (!keeper) return <>{children}</>;
  return <div ref={slot} className={className ? `kept-slot ${className}` : "kept-slot"} />;
}
