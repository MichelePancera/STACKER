/*
 * What's next, on a basic page (docs/ui_restructure.md section 4.1): one piece draws a
 * page's state from next/<page>.json, in one of two forms.
 *   - A state that ends something (`ends: true`) shows a Next bar: "Done. <what happened>",
 *     then the next steps, the first one filled. A state may give its own first words and tone
 *     ("Stopped.", neutral; "Something went wrong.", an error): only what really got done is
 *     drawn with the green tick.
 *   - A state that ends nothing shows the same kind of steps in the page head.
 * Every button is a verb from next/actions.json, so one act has one name everywhere, and a
 * new button can't slip in beside the list.
 *
 * How each step is drawn (so there is never a button that does nothing):
 *   - the page gives it in `on`: a function (a button), an address (a link), an element (a
 *     piece with its own dialog: AddToBank, MoodleDownload), or false (not here);
 *   - else a verb of kind "back" goes to the page you came from, named after it ("Back to
 *     Issue #12"); with none, it is left out;
 *   - else a verb with a page (`to`) is a link built from the page list with `params`, when
 *     they hold every part of its address;
 *   - else it is left out: the page can't do it.
 *
 * Usage, in a page:
 *   <NextSteps page="conversation" state="added" vars={{ name }} params={{ bank, path }}
 *     on={{ download_for_moodle: <MoodleDownload target={...} /> }} />
 */
import { cloneElement, isValidElement, useRef, useState, type ReactElement, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { desktopBridge } from "../api";
import { labelFor, stepsBackTo, useCameFrom } from "../shell/backTrail";
import { canHref, hrefFor, type Params } from "../shell/pages";
import { fillWords, NEXT_BAR_LEAD, nextState, verbOf } from "./nextActions";
import { Icon } from "./ui";

/* What a page gives for one verb: a handler, an address, an element, or false (not here). */
export type StepGiven = (() => unknown) | string | false | ReactElement | undefined;

export interface NextStepsProps {
  /* The next-steps file: the page's id, or the page list's `next` for it. */
  page: string;
  state: string;
  /* Fills {name} and the like in what it says and on its buttons. */
  vars?: Record<string, string | number | undefined>;
  /* The address parts a link step is built from (bank, path, number, quiz...). */
  params?: Params;
  on?: Partial<Record<string, StepGiven>>;
  /* The filled step at the end of the row, at the page's right edge (the editor's head). */
  primaryLast?: boolean;
}

function btnClass(filled: boolean, small: boolean): string {
  return ["btn", filled && "btn--primary", small && "btn--sm"].filter(Boolean).join(" ");
}

/*
 * A step the page does itself. One that takes time (its handler returns a promise) turns until it is done, and a second press
 * does nothing: "Restore this version" seemed dead for two seconds, and was pressed again (T03, 2026-12-30).
 */
function Press({ className, icon, onPress, children }: { className: string; icon?: string; onPress: () => unknown; children: ReactNode }) {
  const [busy, setBusy] = useState(false);
  const running = useRef(false);
  const press = () => {
    if (running.current) return;
    const done = onPress();
    if (!(done instanceof Promise)) return;
    running.current = true;
    setBusy(true);
    const over = () => { running.current = false; setBusy(false); };
    done.then(over, over);
  };
  return (
    <button type="button" className={className} onClick={press} aria-busy={busy || undefined}>
      {busy ? <><span className="spinner" aria-hidden="true" /><span>{children}</span></> : <Inner icon={icon}>{children}</Inner>}
    </button>
  );
}

function Inner({ icon, children }: { icon?: string; children: ReactNode }) {
  return <>{icon ? <Icon name={icon} /> : null}<span>{children}</span></>;
}

export function NextSteps({ page, state, vars = {}, params = {}, on = {}, primaryLast }: NextStepsProps) {
  const from = useCameFrom();
  const navigate = useNavigate();
  const found = nextState(page, state);
  for (const key of Object.keys(on)) verbOf(key); // a key that isn't a verb stops in development
  if (!found) return null;
  const small = !found.ends;
  const order = [...(found.primary ? [found.primary] : []), ...(found.actions ?? [])];

  // Each verb the page can do here, as the thing to draw (told whether it is the filled one).
  const steps: { id: string; draw: (filled: boolean) => ReactNode }[] = [];
  const stepsFor = (id: string, draw: (filled: boolean) => ReactNode) => { steps.push({ id, draw }); };
  for (const id of order) {
    const verb = verbOf(id);
    if (!verb) continue;
    const given = on[id];
    const label = (extra: Record<string, string> = {}) => fillWords(verb.label, { ...vars, ...extra });
    if (given === false) continue;
    if (verb.kind === "back") {
      if (from) {
        const origin = labelFor(from.path);
        // Step back through the history (the page comes back as it was left), as the back link does.
        const onClick = (e: React.MouseEvent) => {
          if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; // a new tab: the plain address
          const back = stepsBackTo(from);
          if (back == null) return;
          e.preventDefault();
          navigate(back);
        };
        stepsFor(id, (filled) => (
          <Link className={btnClass(filled, small)} to={from.path} onClick={onClick}>
            <Inner icon="chev-left">{label({ origin })}</Inner>
          </Link>
        ));
      } else if (typeof given === "string") {
        stepsFor(id, (filled) => <Link className={btnClass(filled, small)} to={given}><Inner icon="chev-left">{label({ origin: labelFor(given) })}</Inner></Link>);
      }
      continue;
    }
    if (typeof given === "function") {
      stepsFor(id, (filled) => (
        <Press className={btnClass(filled, small)} icon={verb.icon} onPress={given}>{label()}</Press>
      ));
      continue;
    }
    if (isValidElement(given)) {
      // A piece of its own (AddToBank, MoodleDownload): told whether it is the filled one, and its size.
      stepsFor(id, (filled) => (typeof given.type === "string" ? given
        : cloneElement(given as ReactElement<{ kind?: string; size?: string }>, { kind: filled ? "primary" : "secondary",
          size: small && !(filled && id === "add_to_bank") ? "sm" : undefined })));
      continue;
    }
    if (typeof given === "string") {
      if (verb.kind === "external") {
        const open = (e: React.MouseEvent) => {
          const bridge = desktopBridge();
          if (bridge.openExternal) { e.preventDefault(); bridge.openExternal(given); }
        };
        stepsFor(id, (filled) => (
          <a className={btnClass(filled, small)} href={given} target="_blank" rel="noreferrer" onClick={open}>
            <Inner>{label()}</Inner><span className="sr-only"> (opens in your browser)</span>
          </a>
        ));
      } else {
        stepsFor(id, (filled) => <Link className={btnClass(filled, small)} to={given}><Inner icon={verb.icon}>{label()}</Inner></Link>);
      }
      continue;
    }
    if (verb.to) {
      const all = { ...params, ...(verb.params ?? {}) };
      if (!canHref(verb.to, all)) continue;
      const href = hrefFor(verb.to, all, verb.query ?? {});
      stepsFor(id, (filled) => <Link className={btnClass(filled, small)} to={href}><Inner icon={verb.icon}>{label()}</Inner></Link>);
    }
  }

  const say = found.say ? fillWords(found.say, vars) : "";
  const shown = primaryLast ? [...steps.slice(1), ...steps.slice(0, 1)] : steps;
  const buttons = steps.length
    ? <div className="btn-group">{shown.map((s) => <span className="next-step" key={s.id}>{s.draw(!!found.primary && s === steps[0])}</span>)}</div>
    : null;
  if (found.ends) {
    const tone = found.tone ?? "done";
    return (
      <div className={`next-bar next-bar--${tone}`} role={tone === "error" ? "alert" : "status"}>
        <p className="next-bar__say"><Icon name={tone === "done" ? "check" : tone === "error" ? "alert" : "info"} />
          <span><b>{found.lead ?? NEXT_BAR_LEAD}</b>{say ? ` ${say}` : ""}</span></p>
        {buttons}
      </div>
    );
  }
  if (!say && !buttons) return null;
  return (
    <div className="next-head">
      {say ? <p className="next-head__say">{say}</p> : null}
      {buttons}
    </div>
  );
}
