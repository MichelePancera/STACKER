/*
 * The design system's components, as React: the same markup and classes the
 * mockup draws (docs/webapp/mockup/src/components.js), so its styles apply
 * unchanged. Only the components the screens built so far need; the rest
 * come over from the mockup when a screen needs them.
 *
 * The rules they carry (mockup design page, "Principles"): one primary button
 * per view, the next step; a status always has a word, never colour alone; a
 * disabled button says why, beside it; every error says what happened, whether
 * anything was lost, and one way out, with the technical details folded.
 */
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { labelFor, pageOf, stepsBackTo, useCameFrom } from "../shell/backTrail";
import { ROAD_ENDS, ROADS, type RoadMade } from "../shell/pages";

// --- Icons: 24 px grid, 1.8 stroke, the mockup's set (core.js) ---------------------

const ICON_PATHS: Record<string, string> = {
  // From the mockup's set, for the first run and Settings (desktop step 3).
  user: '<circle cx="12" cy="8.5" r="3.5"/><path d="M5 20c.8-3.6 3.6-5.5 7-5.5s6.2 1.9 7 5.5"/>',
  print: '<path d="M7 9V4h10v5"/><rect x="4" y="9" width="16" height="8" rx="1.5"/><path d="M7 14h10v6H7z"/>',
  bolt: '<path d="M13 3L5.5 13.5H11L10 21l7.5-10.5H12z"/>',
  analyze: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M20 20l-4.6-4.6"/><path d="M7.8 11.8v1.2M10.5 8.5V13M13.2 10.4V13"/>',
  better: '<path d="M4 17l5.5-5.5 3.5 3.5 7-7.5"/><path d="M15 7.5h5v5"/>',
  copy: '<rect x="8.5" y="8.5" width="11" height="11" rx="1.5"/><path d="M15.5 8.5V5.5a1 1 0 0 0-1-1h-9a1 1 0 0 0-1 1v9a1 1 0 0 0 1 1h3"/>',
  file: '<path d="M7 3.5h7l4.5 4.5v12.5H7z"/><path d="M14 3.5V8h4.5"/>',
  book: '<path d="M4.5 5.5c2.5-1 5-1 7.5.5v13c-2.5-1.5-5-1.5-7.5-.5zM19.5 5.5c-2.5-1-5-1-7.5.5v13c2.5-1.5 5-1.5 7.5-.5z"/>',
  // Three sheets, one behind the other: several questions together.
  several: '<rect x="4" y="9" width="11" height="11" rx="1.5"/><path d="M7 6.2h9.3a1.5 1.5 0 0 1 1.5 1.5V17M10 3.5h9a1.5 1.5 0 0 1 1.5 1.5v9"/>',
  upload: '<path d="M12 19V8M7.5 12.5L12 8l4.5 4.5M5 4.5h14"/>',
  clip: '<path d="M19 11.5l-7.2 7.2a4.5 4.5 0 0 1-6.4-6.4l7.6-7.6a3 3 0 0 1 4.2 4.2l-7.4 7.4a1.5 1.5 0 0 1-2.1-2.1l6.8-6.8"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  stop: '<rect x="7" y="7" width="10" height="10" rx="1.5" fill="currentColor" stroke="none"/>',
  send: '<path d="M4 12h13M13 7l5 5-5 5"/><path d="M20.5 5v14"/>',
  chat: '<path d="M4.5 5.5h15v10h-8l-4.5 4v-4h-2.5z"/>',
  "chev-down": '<path d="M6 9l6 6 6-6"/>',
  "chev-left": '<path d="M15 18l-6-6 6-6"/>',
  "chev-right": '<path d="M9 6l6 6-6 6"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  up: '<path d="M6 15l6-6 6 6"/>',
  down: '<path d="M6 9l6 6 6-6"/>',
  alert: '<path d="M12 3.5l9 16H3z"/><path d="M12 10v4.5M12 17.2v.1"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.6v.1"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.3-4.3"/>',
  refresh: '<path d="M19.5 12a7.5 7.5 0 1 1-2.2-5.3"/><path d="M19.5 4.5v4.5H15"/>',
  external: '<path d="M14 4.5h5.5V10M19.5 4.5L11 13M17.5 14v4.5a1 1 0 0 1-1 1h-11a1 1 0 0 1-1-1v-11a1 1 0 0 1 1-1H10"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.6 9.3a2.5 2.5 0 1 1 3.4 2.3c-.6.3-1 .8-1 1.5v.6M12 16.8v.1"/>',
  more: '<circle cx="6" cy="12" r="1.4" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1.4" fill="currentColor" stroke="none"/><circle cx="18" cy="12" r="1.4" fill="currentColor" stroke="none"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
  sync: '<path d="M5 8h13l-3.5-3.5M19 16H6l3.5 3.5"/>',
  eye: '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/>',
  layout: '<rect x="3.5" y="4.5" width="17" height="15" rx="1.5"/><path d="M14 4.5v15"/>',
  settings: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  download: '<path d="M12 4v11M7.5 10.5L12 15l4.5-4.5M5 19.5h14"/>',
  edit: '<path d="M4.5 19.5h4l10-10-4-4-10 10z"/><path d="M13 7l4 4"/>',
  undo: '<path d="M9 14.5L4.5 10 9 5.5"/><path d="M4.5 10H14a5.5 5.5 0 0 1 0 11h-3"/>',
  trash: '<path d="M5 7h14M10 7V4.5h4V7M7 7l1 13h8l1-13"/>',
  plan: '<path d="M9 6.5h10.5M9 12h10.5M9 17.5h10.5"/><path d="M4.5 6.5h.1M4.5 12h.1M4.5 17.5h.1"/>',
  // Three boxes and the arrows between them: the Pipeline page.
  code: '<path d="M8.5 7.5L4 12l4.5 4.5M15.5 7.5L20 12l-4.5 4.5"/>',
  pipeline: '<rect x="3.5" y="3.5" width="7" height="5" rx="1"/><rect x="13.5" y="9.5" width="7" height="5" rx="1"/><rect x="3.5" y="15.5" width="7" height="5" rx="1"/><path d="M10.5 6h3.5v3.5M13.5 12H7v3.5"/>',
};
export const ICON_NAMES = Object.keys(ICON_PATHS);

export function Icon({ name }: { name: string }) {
  return (
    <svg className={`icon icon-${name}`} viewBox="0 0 24 24" aria-hidden="true" focusable="false"
      dangerouslySetInnerHTML={{ __html: ICON_PATHS[name] ?? "" }} />
  );
}

/* The product mark: seven tiles making a bridge (tools/brand_mark.py in the mockup). */
export function BrandMark() {
  return (
    <svg className="brand__mark" viewBox="0 0 26 26" aria-hidden="true" focusable="false">
      <rect x="1" y="1" width="24" height="24" rx="6" fill="var(--accent)" />
      <path fill="var(--on-accent)" d="M23.40 18.80 L23.38 18.00 L23.30 17.21 L23.18 16.42 L23.01 15.64 L22.79 14.88 L22.52 14.14 L19.32 15.54 L19.49 16.06 L19.64 16.59 L19.75 17.14 L19.83 17.69 L19.88 18.24 L19.90 18.80ZM22.21 13.40 L21.88 12.77 L21.52 12.15 L21.13 11.57 L20.71 11.01 L20.25 10.48 L19.76 9.99 L17.49 12.65 L17.81 12.99 L18.11 13.36 L18.39 13.75 L18.66 14.16 L18.89 14.59 L19.11 15.03ZM19.20 9.48 L18.66 9.07 L18.09 8.69 L17.51 8.35 L16.91 8.05 L16.30 7.80 L15.67 7.59 L14.77 10.97 L15.19 11.12 L15.60 11.29 L15.99 11.50 L16.38 11.74 L16.75 12.00 L17.11 12.29ZM14.96 7.41 L14.31 7.29 L13.66 7.22 L13.00 7.20 L12.34 7.22 L11.69 7.29 L11.04 7.41 L11.70 10.84 L12.13 10.76 L12.56 10.72 L13.00 10.70 L13.44 10.72 L13.87 10.76 L14.30 10.84ZM10.33 7.59 L9.70 7.80 L9.09 8.05 L8.49 8.35 L7.91 8.69 L7.34 9.07 L6.80 9.48 L8.89 12.29 L9.25 12.00 L9.62 11.74 L10.01 11.50 L10.40 11.29 L10.81 11.12 L11.23 10.97ZM6.24 9.99 L5.75 10.48 L5.29 11.01 L4.87 11.57 L4.48 12.15 L4.12 12.77 L3.79 13.40 L6.89 15.03 L7.11 14.59 L7.34 14.16 L7.61 13.75 L7.89 13.36 L8.19 12.99 L8.51 12.65ZM3.48 14.14 L3.21 14.88 L2.99 15.64 L2.82 16.42 L2.70 17.21 L2.62 18.00 L2.60 18.80 L6.10 18.80 L6.12 18.24 L6.17 17.69 L6.25 17.14 L6.36 16.59 L6.51 16.06 L6.68 15.54Z" />
    </svg>
  );
}

// --- Buttons ---------------------------------------------------------------------------

type ButtonKind = "primary" | "secondary" | "quiet" | "danger" | "stop";

interface ButtonProps {
  children: ReactNode;
  kind?: ButtonKind;
  size?: "sm";
  icon?: string;
  onClick?: () => void;
  disabled?: boolean;
  /* Why it is disabled: shown beside it, never only in a tooltip. */
  reason?: string;
  loading?: boolean;
  loadingLabel?: string;
  label?: string;
  expanded?: boolean;
  haspopup?: "menu";
  submit?: boolean;   // it sends the form it is in
  className?: string;
  to?: string;
  /* A hint on hover, as a plain button's title: never the only place something is said. */
  title?: string;
}

export function Button(p: ButtonProps) {
  const cls = ["btn", p.kind && p.kind !== "secondary" && `btn--${p.kind}`, p.size && `btn--${p.size}`,
    p.loading && "is-loading", p.className].filter(Boolean).join(" ");
  const inner = (
    <>
      {p.loading ? <span className="spinner" aria-hidden="true" /> : p.icon ? <Icon name={p.icon} /> : null}
      <span>{p.loading && p.loadingLabel ? p.loadingLabel : p.children}</span>
    </>
  );
  const reasonId = p.reason ? `why-${String(p.children).replace(/\W+/g, "-")}` : undefined;
  const el = p.to ? (
    <Link className={cls} to={p.to} aria-label={p.label} title={p.title}>{inner}</Link>
  ) : (
    <button type={p.submit && !p.loading ? "submit" : "button"} className={cls} onClick={p.loading ? undefined : p.onClick}
      disabled={p.disabled && !p.loading} aria-disabled={p.loading || undefined}
      aria-label={p.label} aria-expanded={p.expanded} aria-haspopup={p.haspopup}
      aria-describedby={reasonId} title={p.title}>
      {inner}
    </button>
  );
  if (!p.reason) return el;
  return <span className="row-s">{el}<span className="btn-reason" id={reasonId}>{p.reason}</span></span>;
}

export function IconButton({ icon, label, onClick, expanded }: { icon: string; label: string; onClick?: () => void; expanded?: boolean }) {
  return (
    <button type="button" className="icon-btn" aria-label={label} title={label} onClick={onClick}
      aria-expanded={expanded} aria-haspopup={expanded === undefined ? undefined : "menu"}>
      <Icon name={icon} />
    </button>
  );
}

// --- Status: a word and a colour, never colour alone -----------------------------------

export type Tone = "" | "success" | "warning" | "danger" | "draft" | "unsaved" | "accent";

/* The app is an alpha: said beside its name wherever the name shows. */
export function AlphaTag() {
  return <span className="alpha-tag" title="This is an alpha version: expect rough edges, and check every question before you use it.">Alpha</span>;
}

export function Badge({ children, tone = "", plain }: { children: ReactNode; tone?: Tone; plain?: boolean }) {
  return <span className={["badge", tone && `badge--${tone}`, plain && "badge--plain"].filter(Boolean).join(" ")}>{children}</span>;
}

/* A question's Moodle tags as small grey labels; nothing when it has none (Michele, 2026-10-05). */
export function Tags({ tags, inline }: { tags: string[]; inline?: boolean }) {
  if (!tags.length) return null;
  return (
    <span className={inline ? "qtags qtags--inline" : "qtags"}>
      <span className="sr-only">Tags: </span>
      {tags.map((t) => <span className="qtag" key={t}>{t}</span>)}
    </span>
  );
}

// --- The road: where a question is ------------------------------------------------------

/* How the version on screen was made decides the road's first steps (plan 3.3). The roads
   and their steps' names are in the page list (shell/pages.json "roads"); "bank": how a
   question in the bank was made isn't recorded, so its road starts at In your bank. */
export type { RoadMade };
/* Where the road ends (D1, decided 2026-10-07): where the bank is used, or In your bank. */
export type RoadEnd = "" | "moodle" | "book" | "both";

/* `passed`: the step it is at is done, and the next is the person's own (Add to bank): "Check with STACK" stayed
   open on a draft STACK had passed (a tester, 2026-12-29). */
export function Road({ current, passed, made, end, lastSub, lastAttention }:
  { current: string; passed?: boolean; made: RoadMade; end: RoadEnd; lastSub?: string; lastAttention?: boolean }) {
  const steps: [string, string][] = (ROADS[made] ?? []).map((s) => [s.id, s.label]);
  const all: [string, string][] = [...steps, ["bank", ROAD_ENDS.bank], ...(end ? [["end", ROAD_ENDS[end]] as [string, string]] : [])];
  const keys = all.map(([k]) => k);
  const at = keys.indexOf(current === "end" && !end ? "bank" : current);
  const index = at < 0 ? keys.indexOf("bank") : at;
  const last = all.length - 1;
  return (
    <ol className="road" aria-label="Where this question is">
      {all.map(([key, name], i) => (
        <RoadStep key={key} name={name} state={i < index || (passed && i === index) ? "done" : i === index ? "current" : "todo"}
          sub={i === last ? lastSub : undefined} attention={i === last && !!lastSub && !!lastAttention}
          line={i < last ? (i < index || (passed && i === index) ? "done" : "todo") : null} />
      ))}
    </ol>
  );
}

function RoadStep({ name, state, sub, attention, line }:
  { name: string; state: "done" | "current" | "todo"; sub?: string; attention: boolean; line: "done" | "todo" | null }) {
  const cls = ["road__step", state === "done" && "is-done", state === "current" && "is-current", attention && "is-attention"].filter(Boolean).join(" ");
  return (
    <>
      <li className={cls} aria-current={state === "current" ? "step" : undefined}>
        <span className="road__dot" aria-hidden="true" />{name}
        {sub ? <span className="road__sub"> · {sub}</span> : null}
        <span className="sr-only">{state === "done" ? " (done)" : state === "current" ? " (current step)" : " (not yet)"}</span>
      </li>
      {line ? <span className={line === "done" ? "road__line is-done" : "road__line"} aria-hidden="true" /> : null}
    </>
  );
}

// --- Menus -------------------------------------------------------------------------------

export interface MenuItem {
  text: string;
  hint?: string;
  /* A hint too long to sit beside the text goes on its own line under it. */
  hintBelow?: boolean;
  icon?: string;
  checked?: boolean;
  /* Its line in shell/control_hints.json, where its text is somebody's content. */
  explain?: string;
  onSelect: () => void;
}
export type MenuEntry = MenuItem | "sep" | { label: string } | { note: string };

/* A button that opens a menu. Escape or a click outside closes it; arrow keys move
   between its items; focus returns to the button. It listens to its own document, not
   `document`: in a window of its own (the chat's, shell/Keep.tsx) that is the window's. */
export function MenuButton({ id, button, items, right }:
  { id: string; button: (open: boolean, toggle: () => void) => ReactNode; items: MenuEntry[]; right?: boolean }) {
  const [open, setOpen] = useState(false);
  const anchor = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const doc = anchor.current?.ownerDocument ?? document;
    const close = (e: MouseEvent) => { if (anchor.current && !anchor.current.contains(e.target as Node)) setOpen(false); };
    doc.addEventListener("mousedown", close);
    anchor.current?.querySelector<HTMLElement>('[role^="menuitem"]')?.focus();
    return () => doc.removeEventListener("mousedown", close);
  }, [open]);
  const backToButton = () => { setOpen(false); anchor.current?.querySelector<HTMLElement>("button")?.focus(); };
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") { e.preventDefault(); backToButton(); return; }
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const all = [...(anchor.current?.querySelectorAll<HTMLElement>('[role^="menuitem"]') ?? [])];
    const at = all.indexOf((anchor.current?.ownerDocument ?? document).activeElement as HTMLElement);
    all[(at + (e.key === "ArrowDown" ? 1 : all.length - 1)) % all.length]?.focus();
  };
  return (
    <div className="popover-anchor" ref={anchor} onKeyDown={onKey}>
      {button(open, () => setOpen(!open))}
      {open ? (
        <div className={right ? "menu menu--right" : "menu"} role="menu" id={`menu-${id}`}>
          {items.map((it, i) => {
            if (it === "sep") return <div className="menu__sep" role="separator" key={i} />;
            if ("label" in it) return <div className="menu__label eyebrow" key={i}>{it.label}</div>;
            if ("note" in it) return <div className="menu__note muted small" key={i}>{it.note}</div>;
            return (
              <button type="button" key={i} className={it.hintBelow ? "menu__item menu__item--stacked" : "menu__item"}
                data-explain={it.explain}
                role={it.checked === undefined ? "menuitem" : "menuitemradio"} aria-checked={it.checked}
                onClick={() => { backToButton(); it.onSelect(); }}>
                {it.icon ? <Icon name={it.icon} /> : null}
                <span className="grow">{it.text}</span>
                {it.hint ? <span className="muted small"><span className="sr-only">, </span>{it.hint}</span> : null}
              </button>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}

// --- Empty, loading, errors --------------------------------------------------------------

export function EmptyState({ title, text, actions }: { title: string; text?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="empty">
      <h2 className="t-h2">{title}</h2>
      {text ? <p className="muted prose">{text}</p> : null}
      {actions ? <div className="btn-group">{actions}</div> : null}
    </div>
  );
}

export function SkeletonRows({ n = 5 }: { n?: number }) {
  return (
    <div className="qlist" aria-busy="true">
      {Array.from({ length: n }, (_, i) => (
        <div className="qrow" key={i}>
          <span className="skel" style={{ width: `${60 + ((i * 17) % 30)}%` }} />
          <span className="skel col-id" />
          <span className="skel col-status" />
          <span className="skel col-date" />
        </div>
      ))}
    </div>
  );
}

/* What happened, whether anything was lost (`safe`), one way out, and the technical details folded. */
export function ErrorCard({ title, safe, actions, details }: { title: string; safe?: ReactNode; actions?: ReactNode; details?: string }) {
  return (
    <div className="err-card" role="alert">
      <p className="err-card__title"><Icon name="alert" /><span>{title}</span></p>
      {/* Words go in a paragraph; anything more (a list of problems) can't sit inside one. */}
      {safe ? (typeof safe === "string" ? <p>{safe}</p> : <div>{safe}</div>) : null}
      {actions ? <div className="btn-group">{actions}</div> : null}
      {details ? (
        <details className="thinking"><summary>Technical details</summary><div className="thinking__text">{details}</div></details>
      ) : null}
    </div>
  );
}

/* The back link at the top of a page: to the page you came from, named after it (issue #23).
   `to` and `label` are where it goes when there was no previous page inside the app (just
   opened, or the address typed or pasted); `label` also names `to` when you did come from there.
   `always`: to `to` wherever you came from, for a page that is part of another. */
export function BackLink({ to, label, always }: { to: string; label: string; always?: boolean }) {
  const from = useCameFrom();
  const navigate = useNavigate();
  if (!from || always) return <Link className="back-link" to={to} aria-label={`Back to ${label}`}><Icon name="chev-left" />{label}</Link>;
  const name = pageOf(from.path.split(/[?#]/)[0]) === pageOf(to.split(/[?#]/)[0]) ? label : labelFor(from.path);
  const onClick = (e: React.MouseEvent) => {
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; // a new tab or window: the plain address
    const steps = stepsBackTo(from);
    if (steps == null) return;
    e.preventDefault();
    navigate(steps);
  };
  return <Link className="back-link" to={from.path} onClick={onClick} aria-label={`Back to ${name}`}><Icon name="chev-left" />{name}</Link>;
}

// --- Dialogs ------------------------------------------------------------------------------

/* A modal dialog (mockup C.dialog): focus moves into it and back to where it came from;
   Escape and the × close it unless `blocking` (a save in flight can't be walked away from).
   Focus is read from its own document (the chat's own window has one of its own). */
export function Dialog({ title, children, foot, onClose, blocking, alert, wide }:
  { title: string; children: ReactNode; foot?: ReactNode; onClose: () => void; blocking?: boolean; alert?: boolean; wide?: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  const since = useRef(0);   // a double click on what opens it: the second press fell outside it and closed it at once
  useEffect(() => { since.current = Date.now(); }, []);
  useEffect(() => {
    const doc = box.current?.ownerDocument ?? document;
    const opener = doc.activeElement as HTMLElement | null;
    const first = box.current?.querySelector<HTMLElement>(".dialog__body input, .dialog__body select, .dialog__body textarea, .dialog__foot .btn--primary, .dialog__foot button");
    first?.focus();
    // Back to what opened it; a dialog that opened by itself (the first-run map, ?start=1) has no
    // opener, and focus fell to <body> (the walk round of 2026-10-30): the page's heading then.
    return () => {
      if (opener && opener !== doc.body && opener.isConnected) { opener.focus(); return; }
      const heading = doc.querySelector<HTMLElement>("main h1");
      if (!heading) return;
      if (!heading.hasAttribute("tabindex")) { heading.setAttribute("tabindex", "-1"); heading.classList.add("h1-focus"); }
      heading.focus();
    };
  }, []);
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "Escape" && !blocking) { e.stopPropagation(); onClose(); return; }
    if (e.key !== "Tab" || !box.current) return;
    // Keep Tab inside the dialog.
    const all = [...box.current.querySelectorAll<HTMLElement>("button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), a[href]")];
    if (!all.length) return;
    const at = all.indexOf(box.current.ownerDocument.activeElement as HTMLElement);
    if (e.shiftKey && at <= 0) { e.preventDefault(); all[all.length - 1].focus(); }
    else if (!e.shiftKey && at === all.length - 1) { e.preventDefault(); all[0].focus(); }
  };
  return (
    <div className="scrim" onMouseDown={(e) => { if (e.target === e.currentTarget && !blocking && Date.now() - since.current > 500) onClose(); }}>
      <div className={wide ? "dialog dialog--wide" : "dialog"} role={alert ? "alertdialog" : "dialog"} aria-modal="true" aria-labelledby="dlg-title" ref={box} onKeyDown={onKey}>
        <div className="dialog__head">
          <h2 className="t-h2" id="dlg-title">{title}</h2>
          {blocking ? null : <IconButton icon="x" label="Close" onClick={onClose} />}
        </div>
        <div className="dialog__body">{children}</div>
        {foot ? <div className="dialog__foot">{foot}</div> : null}
      </div>
    </div>
  );
}

// --- Toasts -------------------------------------------------------------------------------

/* A short note that something happened ("Saved · just now"). A failure is always also shown
   where it happened, never only here (mockup C.toast). */
interface ToastItem { id: number; text: string; done?: boolean }
const ToastContext = createContext<(text: string, done?: boolean) => void>(() => undefined);
let nextToast = 0;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const show = useCallback((text: string, done?: boolean) => {
    const id = ++nextToast;
    setToasts((t) => [...t.slice(-2), { id, text, done }]);
    window.setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 6000);
  }, []);
  return (
    <ToastContext.Provider value={show}>
      {children}
      <div className="toast-region" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div className="toast" key={t.id}>
            {t.done ? <Icon name="check" /> : null}
            <span className="grow">{t.text}</span>
            <button type="button" className="chip__x" aria-label="Dismiss" onClick={() => setToasts((all) => all.filter((x) => x.id !== t.id))}>
              <Icon name="x" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);
