/*
 * The design system as a page (the mockup's screens/design.js, for what is built so
 * far): its tokens, type, spacing, icons, and each component in its states. Every
 * specimen is drawn by the same components the pages use, so it can't drift from them.
 * Contrast for every text and edge pair is checked in both themes by
 * webapp/web/tools/contrast_check.py; this page also measures the theme showing now.
 */
import { useEffect, useRef, type ReactNode } from "react";
import { Badge, Button, EmptyState, ErrorCard, Icon, ICON_NAMES, IconButton, MenuButton, Road, SkeletonRows, Tags } from "../components/ui";
import { useScreen } from "../chat/useChat";
import { APP_NAME } from "../shell/appName";

const TOKENS: [string, [string, string][]][] = [
  ["Neutrals", [["bg", "page"], ["surface", "cards, panels, dialogs"], ["sunken", "code fields, table heads"], ["ink", "body text"], ["muted", "hints, summaries"], ["border", "hairlines (decorative)"], ["border-strong", "control edges (3:1)"]]],
  ["Accent: one per view, the next step", [["accent", "primary button, active step"], ["accent-ink", "links, selected text"], ["accent-soft", "selected rows, chips"], ["focus", "focus ring"]]],
  ["Status: always with a word", [["success", "In your bank, Correct"], ["warning", "Partially correct, waiting for you"], ["danger", "Incorrect, doesn't build, Stop"], ["draft", "Draft, New"], ["unsaved", "Your unsaved edit"]]],
];
const BACKGROUNDS = ["bg", "surface", "sunken", "border", "accent-soft"];

function Spec({ label, children }: { label: string; children: ReactNode }) {
  return <div className="ds-specimen"><span className="ds-label">{label}</span>{children}</div>;
}
function State({ label, children }: { label: string; children: ReactNode }) {
  return <div><span className="ds-label">{label}</span>{children}</div>;
}
function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return <section className="stack" id={`ds-${id}`} aria-labelledby={`ds-${id}-h`}><h2 className="t-h1" id={`ds-${id}-h`}>{title}</h2>{children}</section>;
}

/* WCAG contrast of a token against the surface and the page, in the theme showing now. */
function useMeasuredSwatches(root: React.RefObject<HTMLDivElement | null>) {
  useEffect(() => {
    const cs = getComputedStyle(document.documentElement);
    const lum = (hex: string) => {
      const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
      return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
    };
    const ratio = (a: string, b: string) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
    root.current?.querySelectorAll<HTMLElement>("[data-token]").forEach((el) => {
      const token = el.dataset.token!;
      const value = cs.getPropertyValue(`--${token}`).trim();
      if (!/^#[0-9a-f]{6}$/i.test(value)) return;
      el.querySelector(".v")!.textContent = value;
      el.querySelector(".r")!.textContent = BACKGROUNDS.includes(token) ? "background"
        : `${ratio(value, cs.getPropertyValue("--surface").trim()).toFixed(2)}:1 on surface · ${ratio(value, cs.getPropertyValue("--bg").trim()).toFixed(2)}:1 on page`;
    });
  }, [root]);
}

export function DesignPage() {
  const root = useRef<HTMLDivElement>(null);
  useMeasuredSwatches(root);
  useEffect(() => { document.title = `Design system · ${APP_NAME}`; }, []);
  useScreen({ page: "other" });
  return (
    <div className="page" ref={root}>
      <div className="page-head"><div className="page-head__title">
        <p className="eyebrow">Design system</p>
        <h1 className="t-h1">{APP_NAME}: design system</h1>
        <p className="muted prose">Tokens, one type family, a 4 px spacing scale and the components the built screens use, in both themes, WCAG 2.1 AA. The mockup's design page is the reference for those not built yet.</p>
      </div></div>

      <Section id="principles" title="Principles">
        <ol className="stack-s prose">
          <li><b>One primary per view</b>: the filled teal button is always the next step. Everything else is secondary or quiet.</li>
          <li><b>Never colour alone</b>: every status carries a word.</li>
          <li><b>A disabled button says why</b>, beside it, in words.</li>
          <li><b>Every error</b> says what happened, whether anything was lost, and one way out; technical details fold.</li>
          <li><b>Hairlines, not shadows</b>: shadows only on what floats (menus, dialogs).</li>
          <li><b>Plain words</b>; nothing moves unless it means something, and nothing moves under reduced motion.</li>
        </ol>
      </Section>

      <Section id="colour" title="Colour">
        {TOKENS.map(([group, list]) => (
          <div className="stack-s" key={group}>
            <h3 className="t-h3">{group}</h3>
            <div className="ds-grid">
              {list.map(([token, use]) => (
                <div className="swatch" data-token={token} key={token}>
                  <div className="swatch__chip" style={{ background: `var(--${token})` }} aria-hidden="true" />
                  <div className="swatch__meta"><span><b>--{token}</b> <span className="tech v" /></span><span className="muted">{use}</span><span className="tech r" /></div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </Section>

      <Section id="type" title="Type">
        <Spec label="h1 · 22/30 · 700 · page and question titles"><span className="t-h1">Determine a cartesian equation of the plane</span></Spec>
        <Spec label="h2 · 18/26 · 650 · card and dialog titles"><span className="t-h2">This version can't be shown.</span></Spec>
        <Spec label="body · 16/24"><span>Write it the way you'd explain it to a colleague.</span></Spec>
        <Spec label="small · 14/20 · hints, captions"><span className="small muted">Nothing is charged until you send.</span></Spec>
        <Spec label="eyebrow · 12/16 · the only capitals"><span className="eyebrow">Try it as a student</span></Spec>
        <Spec label="code · IBM Plex Mono"><code>q1: ev(u1/sqrt(u1 . u1), simp); l1 I| O0</code></Spec>
      </Section>

      <Section id="icons" title="Icons">
        <div className="ds-grid" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(110px, 1fr))" }}>
          {ICON_NAMES.map((n) => <div className="swatch" key={n} style={{ padding: 10, display: "flex", gap: 8, alignItems: "center" }}><Icon name={n} /><span className="ds-label">{n}</span></div>)}
        </div>
      </Section>

      <Section id="actions" title="Actions">
        <Spec label="Button kinds">
          <div className="ds-states">
            <State label="primary (one per view)"><Button kind="primary">Add to bank</Button></State>
            <State label="secondary"><Button>Try again</Button></State>
            <State label="quiet"><Button kind="quiet" icon="refresh">New variant</Button></State>
            <State label="danger"><Button kind="danger">Remove</Button></State>
            <State label="stop"><Button kind="stop">Stop</Button></State>
            <State label="small"><Button size="sm" icon="clock">Version 2 of 3</Button></State>
            <State label="loading"><Button loading loadingLabel="Saving…">Save</Button></State>
            <State label="disabled, with its reason"><Button kind="quiet" size="sm" disabled reason="This question has one variant">New variant</Button></State>
            <State label="icon button"><IconButton icon="refresh" label="Read the bank again" /></State>
          </div>
        </Spec>
        <Spec label="Menu (opens on click; Escape closes, arrows move)">
          <MenuButton id="ds" items={[{ text: "Version 3 · current", hint: "4 Oct 2026", checked: true, onSelect: () => undefined }, { text: "Version 2", hint: "19 Aug 2026", checked: false, onSelect: () => undefined }]}
            button={(open, toggle) => <Button size="sm" icon="clock" onClick={toggle} expanded={open} haspopup="menu">Version 3 of 3 · current</Button>} />
        </Spec>
      </Section>

      <Section id="status" title="Status">
        <Spec label="Badges: a word and a colour">
          <div className="ds-states">
            <State label="in bank"><Badge tone="success">In your bank · v3</Badge></State>
            <State label="draft"><Badge tone="draft">Draft open</Badge></State>
            <State label="unsaved"><Badge tone="unsaved">Your edit</Badge></State>
            <State label="correct"><Badge tone="success">Correct</Badge></State>
            <State label="partial"><Badge tone="warning">Partially correct</Badge></State>
            <State label="incorrect"><Badge tone="danger">Incorrect</Badge></State>
          </div>
        </Spec>
        <Spec label="Tags"><Tags tags={["vectors", "U07", "plane"]} /></Spec>
        <Spec label="Road: where a question is (D1: it ends where the bank is used, or at In your bank)">
          <Road current="build" made="ai" end="moodle" />
          <Road current="check" made="hand" end="" />
          <Road current="bank" made="bank" end="moodle" />
          <Road current="bank" made="bank" end="book" lastSub="not yet" />
        </Spec>
      </Section>

      <Section id="forms" title="Forms">
        <Spec label="Search, select">
          <div className="ds-states">
            <State label="input"><input className="input" placeholder="Search questions, idnumbers, tags…" aria-label="Example search" /></State>
            <State label="select"><select className="select" aria-label="Example category"><option>Category: All</option></select></State>
            <State label="disabled"><input className="input" value="read-only" disabled aria-label="Disabled example" readOnly /></State>
          </div>
        </Spec>
      </Section>

      <Section id="feedback" title="Feedback">
        <Spec label="Error card"><ErrorCard title="We couldn't open this question." safe="Nothing was changed." actions={<Button size="sm">Try again</Button>} details="502: Couldn't read the question's versions" /></Spec>
        <Spec label="Empty state"><EmptyState title="Your bank is empty." text="Questions you add to this bank appear here." /></Spec>
        <Spec label="Loading"><p className="row-s muted"><span className="spinner" aria-hidden="true" />Opening your bank…</p><SkeletonRows n={2} /></Spec>
      </Section>
    </div>
  );
}
