/*
 * Which AI model works, and about what a question costs with it: a line where work is started, under "How should it work?",
 * and the dialog its Change opens.
 *
 * It stood in the top bar, "3 models · $0", the first thing anybody saw: a price before there was anything to pay for, and
 * behind it forty models with a price for a million tokens (Michele, 2026-12-31: "I don't know what it refers to, and it
 * worries me"). Now it is said where a question is about to be made, in cents for that question; the dialog has three
 * choices, and the whole list one click behind them.
 */
import { useState } from "react";
import { Link } from "react-router";
import { settingsApi, type ApiError, type AssistantsView } from "../api";
import { hrefFor } from "../shell/pages";
import { inCents, modelName, modelsInUse, tellModels, useModels } from "../settings/models";
import { aKey, useDesktopSettings, useId } from "../settings/parts";
import { ModelOptions } from "./ModelOptions";
import { LIGHTNING } from "./Modes";
import { Button, Dialog, Icon, useToast } from "./ui";

const KINDS: Record<string, [string, string]> = {
  recommended: ["Recommended", "Each assistant on the model that does its job well."],
  cheapest: ["Cheapest", "Fast. Read what it writes with more care."],
  strongest: ["Strongest", "For the hardest questions."],
};

/* "Claude Sonnet 5.6 and Claude Haiku 5.5": the ones that do most of the work. */
function named(view: AssistantsView, ids: string[]): string {
  const names = [...new Set(ids.map((id) => modelName(view, id)))];
  return names.length < 3 ? names.join(" and ") : `${names[0]} and ${names.length - 1} others`;
}

/* `mode`: the way of working picked (components/Modes.tsx). One of a person's own has no usual cost: only the model is said. */
export function ModelLine({ mode }: { mode: string }) {
  const view = useModels();
  const [open, setOpen] = useState(false);
  if (!view) return null;
  const usual = view.typical[mode];
  return (
    <div className="small muted">
      {usual ? `${usual.usd < 0.005 ? "Under 1¢" : `About ${inCents(usual.usd)}`} a question, with ${named(view, usual.models)}.` : `With ${named(view, modelsInUse(view))}.`}{" "}
      <button type="button" className="link-btn" onClick={() => setOpen(true)} aria-label="Change the AI model">Change</button>
      {open ? <ModelDialog onClose={() => setOpen(false)} /> : null}
    </div>
  );
}

export function ModelDialog({ onClose }: { onClose: () => void }) {
  const view = useModels();
  const desktop = useDesktopSettings();
  const toast = useToast();
  const [saving, setSaving] = useState("");
  const [problem, setProblem] = useState("");
  const id = useId("one-model");
  if (!view) return null;
  const used = modelsInUse(view);
  const one = used.length === 1 ? used[0] : "";
  const asRecommended = view.agents.every((a) => a.model === a.recommended.model);
  const now = asRecommended ? "recommended" : one;
  const why = (key: string) => {
    const provider = desktop.view?.ai.providers.find((p) => p.env === key);
    return !provider ? "coming later" : provider.saved ? "" : `needs ${aKey(provider.short)}`;
  };
  const pick = (model: string) => {
    if (model === now || saving) return;
    setSaving(model);
    setProblem("");
    settingsApi.setModel(model).then((v) => {
      tellModels(v);
      toast(model === "recommended" ? "Back to the recommended models, from the next answer." : `On ${modelName(v, model)}, from the next answer.`, true);
      onClose();
    }, (e: ApiError) => setProblem(e.detail)).finally(() => setSaving(""));
  };
  return (
    <Dialog title="Which AI model?" onClose={onClose} wide foot={<Button onClick={onClose}>Close</Button>}>
      <div className="stack">
        <div className="choice-cards choice-cards--three" role="radiogroup" aria-label="Which AI model">
          {view.suggested.map((s) => {
            const [title, says] = KINDS[s.kind] ?? [modelName(view, s.id), ""];
            const quick = s.typical[LIGHTNING], careful = s.typical.standard;
            return (
              <button type="button" role="radio" key={s.id} className="choice" aria-checked={now === s.id} disabled={!!saving} onClick={() => pick(s.id)}>
                <span className="choice__title">{title}{now === s.id ? <Icon name="check" /> : null}</span>
                <span className="small">{named(view, (careful ?? quick)?.models ?? [s.id])}</span>
                {quick && careful ? <span className="small choice__cost">{`Quick ${inCents(quick.usd)} · Careful ${inCents(careful.usd)}`}</span> : null}
                <span className="muted small">{says}</span>
              </button>
            );
          })}
        </div>
        <p className="muted small">About what one question costs, from questions made while this app was tested. You pay the AI provider, never this app.</p>
        {problem ? <p className="small field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
        <details className="stack-s">
          <summary>All the models</summary>
          <label htmlFor={id} className="small">One model for every assistant</label>
          <select id={id} className="select" value={one} disabled={!!saving} onChange={(e) => pick(e.target.value)}>
            {one ? null : <option value="" disabled>{`Now: ${named(view, used)}`}</option>}
            <ModelOptions models={view.models} chosen={one} off={(m) => why(m.key)} />
          </select>
          <p className="small muted">Prices are for a million tokens, read / written{view.prices_checked ? `, checked ${dayWords(view.prices_checked)}` : ""}.
            Models from other makers show here once you add <Link to={hrefFor("settings", { section: "keys" })} onClick={onClose}>their key</Link>.</p>
          <p className="small"><Link to={hrefFor("pipeline")} onClick={onClose}>A different model for each assistant</Link></p>
        </details>
      </div>
    </Dialog>
  );
}

function dayWords(iso: string): string {
  const day = new Date(`${iso}T12:00`);
  if (Number.isNaN(day.getTime())) return "lately";
  return day.toDateString() === new Date().toDateString() ? "today" : `on ${day.toLocaleDateString(undefined, { day: "numeric", month: "short" })}`;
}
