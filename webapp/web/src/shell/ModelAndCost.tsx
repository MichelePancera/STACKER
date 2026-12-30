/*
 * In the top bar of every page: which model is at work and what it has cost today, live; a press changes the model, one
 * for all the assistants, from their next answer (Michele, 2026-12-30: "it should always be clear which model I'm using, I
 * want to be able to change the model easily, and I want to see the cost live somewhere").
 *
 * A model for each assistant stays on the Assistants page; the chip then says how many there are. Desktop only: elsewhere
 * the models are the server's own.
 */
import { ModelOptions } from "../components/ModelOptions";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { settingsApi, type ApiError, type AssistantsView } from "../api";
import { useChat } from "../chat/useChat";
import { isLive } from "../chat/conversation";
import { Icon, useToast } from "../components/ui";
import { aKey, useDesktopSettings, useId } from "../settings/parts";
import { hrefFor } from "./pages";

const dollars = (n: number) => (n === 0 ? "$0" : n < 0.005 ? "under 1¢" : `$${n.toFixed(2)}`);
const short = (name: string) => name.replace(/^Claude /, "");
const DEAR = 15;   // dollars for a million tokens written

export function ModelAndCost() {
  const desktop = useDesktopSettings();
  const chat = useChat();
  const toast = useToast();
  const [view, setView] = useState<AssistantsView | null>(null);
  const [spent, setSpent] = useState<{ today: number; month: number } | null>(null);
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState("");
  const box = useRef<HTMLDivElement>(null);
  const id = useId("one-model");
  const hasKey = !!desktop.view?.ai.providers.some((p) => p.saved);
  const on = desktop.available === true && hasKey;

  const readModels = useCallback(() => { settingsApi.assistants().then(setView, () => undefined); }, []);
  useEffect(() => { if (on) readModels(); }, [on, readModels, open]);
  // Often while something is at work, else now and then: the server reads only the lines added since.
  const working = isLive(chat.sitting?.state ?? null) && chat.sitting?.state?.state !== "waiting_for_user";
  useEffect(() => {
    if (!on) return;
    const read = () => { if (!document.hidden) settingsApi.spending().then(setSpent, () => undefined); };
    read();
    const timer = window.setInterval(read, working || open ? 3000 : 10_000);
    return () => window.clearInterval(timer);
  }, [on, working, open]);
  useEffect(() => {
    if (!open) return;
    const away = (e: Event) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !box.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", away);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", away); };
  }, [open]);

  if (!on || !view) return null;
  const used = [...new Set(view.agents.filter((a) => a.enabled).map((a) => a.model))];
  const nameOf = (m: string) => view.models.find((one) => one.id === m)?.name ?? m;
  const one = used.length === 1 ? used[0] : "";
  const label = one ? short(nameOf(one)) : `${used.length} models`;
  const conversation = (chat.sitting?.events ?? []).reduce((sum, e) => sum + (e.kind === "cost" ? Number(e.details?.cost_usd ?? 0) : 0), 0);
  const why = (key: string) => {
    const provider = desktop.view?.ai.providers.find((p) => p.env === key);
    return !provider ? "coming later" : provider.saved ? "" : `needs ${aKey(provider.short)}`;
  };
  const pick = (model: string) => {
    setSaving(true);
    setProblem("");
    settingsApi.setModel(model).then((v) => { setView(v); toast(`Every assistant is on ${nameOf(model)} from its next answer.`, true); },
      (e: ApiError) => setProblem(e.detail)).finally(() => setSaving(false));
  };
  const today = spent ? dollars(spent.today) : "";
  return (
    <div className="popover-anchor" ref={box}>
      <button type="button" className={working ? "model-chip is-working" : "model-chip"} aria-expanded={open} onClick={() => setOpen(!open)}
        title={`The AI model in use, and what it has cost today.\n${used.map(nameOf).join(", ")}`}
        aria-label={`Model: ${label}${today ? `. Spent today: ${today}` : ""}. Change the model`}>
        <span className="model-chip__name">{label}</span>{today ? <span className="model-chip__cost">{today}</span> : null}<Icon name="chev-down" />
      </button>
      {open ? (
        <div className="menu menu--right model-panel stack-s" role="dialog" aria-label="The AI model and what it costs">
          <label htmlFor={id}><b>Model for every assistant</b></label>
          <select id={id} className="select" value={one} disabled={saving} onChange={(e) => pick(e.target.value)}>
            {one ? null : <option value="" disabled>{`${used.length} different ones: ${used.map((m) => short(nameOf(m))).join(", ")}`}</option>}
            <ModelOptions models={view.models} chosen={one} off={(m) => why(m.key)} />
          </select>
          <p className="small muted">The prices are for a million tokens, read / written. {(view.models.find((m) => m.id === one)?.price?.[1] ?? 0) > DEAR ? "One of the best, and one of the dearest. " : /haiku/i.test(one) ? "Fast, and cents a question. Read what it writes with care. " : ""}
            It changes from the next answer, in the open conversation too. A way of working with models of its own keeps them.</p>
          {problem ? <p className="small field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
          <dl className="model-panel__spent">
            {conversation > 0 ? <><dt>This conversation</dt><dd>{dollars(conversation)}</dd></> : null}
            <dt>Today</dt><dd>{today || "…"}</dd><dt>This month</dt><dd>{spent ? dollars(spent.month) : "…"}</dd>
          </dl>
          <p className="small muted">Counted on this computer from each call's length and the provider's prices. The bill is the provider's.</p>
          <Link className="small" to={hrefFor("pipeline")} onClick={() => setOpen(false)}>A different model for each assistant</Link>
        </div>
      ) : null}
    </div>
  );
}
