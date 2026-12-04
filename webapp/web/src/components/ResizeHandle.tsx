/*
 * A handle on a side panel's left edge that makes it wider or narrower (Michele, 2026-10-23:
 * "make the width of the chat and the preview adjustable"). Drag it, or focus it and use the
 * arrow keys; a double-click (or Home) goes back to the panel's own width. The width is a CSS
 * variable on the page's root, so every place that panel is shown follows it (the chat on any
 * page and in the AI author's column), and it is remembered in this browser only: a viewer's
 * convenience, so if the browser can't remember, the panel simply opens at its own width.
 * A screen reader hears the width, its least and its most (aria-valuenow/min/max; the walk round
 * of 2026-10-30: a focusable separator without them, and its focus ring removed).
 */
import { useLayoutEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";

export interface PanelWidth {
  /* The CSS variable the layout reads, e.g. "--chat-w". */
  cssVar: string;
  /* Where it is remembered (localStorage). */
  key: string;
  min: number;
  /* At most this share of the window, so the page beside it always keeps room. */
  maxShare: number;
  /* What the handle is called for a screen reader. */
  label: string;
}

export const CHAT_WIDTH: PanelWidth = { cssVar: "--chat-w", key: "width-chat", min: 300, maxShare: 0.6, label: "Chat width" };
export const PREVIEW_WIDTH: PanelWidth = { cssVar: "--preview-w", key: "width-preview", min: 300, maxShare: 0.65, label: "Preview width" };
/* A conversation's own panel on its AI page while the tab's chat is another one (a batch question's Planner beside the
   Coordinator's dock, Michele 2026-12-03: "the middle chat is hard to read"): a width of its own, apart from the dock's. */
export const SIDE_CHAT_WIDTH: PanelWidth = { cssVar: "--side-chat-w", key: "width-side-chat", min: 300, maxShare: 0.5, label: "Conversation width" };

const STEP = 24; // an arrow key's move, in pixels

function setWidth(panel: PanelWidth, px: number | null) {
  const root = document.documentElement.style;
  // min(…vw) keeps the panel within its share when the window gets narrower later.
  if (px === null) root.removeProperty(panel.cssVar);
  else root.setProperty(panel.cssVar, `min(${Math.round(px)}px, ${panel.maxShare * 100}vw)`);
}

function clamp(panel: PanelWidth, px: number): number {
  return Math.max(panel.min, Math.min(px, window.innerWidth * panel.maxShare));
}

function remember(panel: PanelWidth, px: number | null) {
  try {
    if (px === null) localStorage.removeItem(panel.key);
    else localStorage.setItem(panel.key, String(Math.round(px)));
  } catch { /* fine: not remembered */ }
}

/* At start: the widths this browser remembers. */
export function applyRememberedWidths() {
  for (const panel of [CHAT_WIDTH, PREVIEW_WIDTH, SIDE_CHAT_WIDTH]) {
    try {
      const px = Number(localStorage.getItem(panel.key));
      if (px > 0) setWidth(panel, px);
    } catch { /* fine: own width */ }
  }
}

export function ResizeHandle({ panel }: { panel: PanelWidth }) {
  const drag = useRef<{ x: number; width: number } | null>(null);
  const handle = useRef<HTMLDivElement>(null);
  const current = () => handle.current?.parentElement?.getBoundingClientRect().width ?? panel.min;
  // The panel's width as drawn, for the screen reader's numbers: followed as it changes (a drag, a key, the window).
  const [width, setShown] = useState(panel.min);
  useLayoutEffect(() => {
    const box = handle.current?.parentElement;
    if (!box) return;
    const measure = () => setShown(Math.round(box.getBoundingClientRect().width));
    measure();
    const watch = new ResizeObserver(measure);
    watch.observe(box);
    return () => watch.disconnect();
  }, []);
  const most = Math.max(panel.min, Math.round(window.innerWidth * panel.maxShare));

  const onPointerDown = (e: PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    e.preventDefault();
    e.currentTarget.setPointerCapture(e.pointerId);
    drag.current = { x: e.clientX, width: current() };
    document.body.classList.add("is-resizing");
  };
  const onPointerMove = (e: PointerEvent<HTMLDivElement>) => {
    if (!drag.current) return;
    // The handle is on the panel's left edge: moving left makes it wider.
    setWidth(panel, clamp(panel, drag.current.width + drag.current.x - e.clientX));
  };
  const onPointerUp = () => {
    if (!drag.current) return;
    drag.current = null;
    document.body.classList.remove("is-resizing");
    remember(panel, current());
  };
  const reset = () => { setWidth(panel, null); remember(panel, null); };
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const by = e.key === "ArrowLeft" ? STEP : e.key === "ArrowRight" ? -STEP : 0;
    if (e.key === "Home") { e.preventDefault(); reset(); return; }
    if (!by) return;
    e.preventDefault();
    const px = clamp(panel, current() + by);
    setWidth(panel, px);
    remember(panel, px);
  };

  return (
    <div ref={handle} className="resize-handle" role="separator" aria-orientation="vertical" aria-label={panel.label}
      aria-valuenow={Math.min(Math.max(width, panel.min), most)} aria-valuemin={panel.min} aria-valuemax={most}
      aria-valuetext={`${width} pixels wide`}
      title="Drag to change the width; double-click for the usual width" tabIndex={0}
      onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={onPointerUp} onPointerCancel={onPointerUp}
      onDoubleClick={reset} onKeyDown={onKeyDown} />
  );
}
