/*
 * Each assistant's switch, model and thinking effort. They are the desktop app's choices
 * (assistants.json, through /api/settings/assistants); elsewhere the server's .env sets the
 * models, and `available` is false.
 *
 * One home for changing them: the assistant's box on the Pipeline page (docs/ui_restructure.md
 * 9 Q3, issue #22 done differently, #27's one editor per setting). OnOff, ModelPick and EffortPick
 * are the controls, used there only. Pipeline › Instructions shows the same three read-only, beside
 * a link to the Pipeline (OnShown, ModelShown, EffortShown), so all of them can still be seen side
 * by side (Michele, 2026-10-23). What applies to all of them (prompt caching, back to recommended,
 * the batch limits) is folded on the Pipeline page, "For all assistants" (ForAllAssistants below;
 * it was Settings > Assistants until 2026-10-30).
 */
import { ModelOptions } from "../components/ModelOptions";
import { useCallback, useEffect, useState } from "react";
import { settingsApi, type ApiError, type AssistantRow, type AssistantsView, type SettingsView } from "../api";
import { Button, Icon, useToast } from "../components/ui";
import { useChat } from "../chat/useChat";
import { tellModels, useModels } from "./models";
import { aKey, reloadSettings, useDesktopSettings, useId } from "./parts";

/* What a save sends: the models and efforts that differ from the recommended, and every switch. */
export function saveBody(view: AssistantsView) {
  const agents: Record<string, { model: string; effort?: string }> = {};
  view.agents.forEach((a) => {
    if (a.model !== a.recommended.model || a.effort !== a.recommended.effort) agents[a.agent] = { model: a.model, effort: a.efforts.length ? a.effort : undefined };
  });
  const enabled: Record<string, boolean> = {};
  view.agents.forEach((a) => { if (a.can_switch_off) enabled[a.agent] = a.enabled; });
  return { agents, enabled, cache_ttl: view.cache_ttl };
}

// The chat's records of a change to them (agents/agent_settings.py): a /model command, an
// assistant switching one on or off when asked (agents/assistant_switch.py).
const CHANGED = new Set(["model_changed", "effort_changed", "enabled_changed"]);

export type AssistantChange = { model?: string; effort?: string; enabled?: boolean };
export type Assistants = ReturnType<typeof useAssistants>;

export function useAssistants() {
  const desktop = useDesktopSettings();
  const toast = useToast();
  const [view, show] = useState<AssistantsView | null>(null);
  const setView = useCallback((v: AssistantsView) => { show(v); tellModels(v); }, []);
  const shared = useModels();   // changed elsewhere: the dialog under "How should it work?"
  useEffect(() => { if (shared) show(shared); }, [shared]);
  const [problem, setProblem] = useState<string | null>(null);
  const load = useCallback(() => {
    settingsApi.assistants().then((v) => setView(v), (e: ApiError) => setProblem(e.detail));
  }, [setView]);
  useEffect(() => { if (desktop.available) load(); }, [desktop.available, load]);
  const chat = useChat();
  const changedFromChat = chat.sitting?.events.filter((e) => e.event && CHANGED.has(e.event)).length ?? 0;
  useEffect(() => { if (changedFromChat && desktop.available) load(); }, [changedFromChat, desktop.available, load]);

  /* Why a model can't be picked here ("needs an xAI key"); "" when it can. */
  /* A model's key maps to its provider by the key's variable; a key Settings can't hold yet (DeepSeek's own,
     a self-hosted or local model's address) is "coming later". */
  const unusable = (key: string) => {
    const provider = desktop.view?.ai.providers.find((p) => p.env === key);
    if (!provider) return "coming later";
    return provider.saved ? "" : `needs ${aKey(provider.short)}`;
  };

  /* Change one assistant and save at once; a model without the effort chosen takes its first. */
  const change = (agent: string, patch: AssistantChange) => {
    if (!view) return;
    const agents = view.agents.map((a) => {
      if (a.agent !== agent) return a;
      const model = patch.model ?? a.model;
      const efforts = view.models.find((m) => m.id === model)?.efforts ?? [];
      const effort = patch.effort ?? (efforts.includes(a.effort) ? a.effort : efforts[0] ?? a.effort);
      return { ...a, model, effort, efforts, enabled: patch.enabled ?? a.enabled };
    });
    const next = { ...view, agents };
    setView(next); // shown at once; the server's answer replaces it
    setProblem(null);
    const name = agents.find((a) => a.agent === agent)?.name ?? agent;
    settingsApi.saveAssistants(saveBody(next)).then((v) => {
      setView(v);
      toast(patch.enabled === undefined ? `${name}: saved. New conversations use it.`
        : `${name} is ${patch.enabled ? "on" : "off"} from the next conversation.`, true);
    }, (e: ApiError) => { setProblem(e.detail); load(); });
  };

  /* What applies to all of them: prompt caching (Anthropic models only), and every model back to the recommended. */
  const saveAll = (next: AssistantsView) => {
    setView(next);
    setProblem(null);
    settingsApi.saveAssistants(saveBody(next)).then((v) => { setView(v); toast("Saved. New conversations use it.", true); },
      (e: ApiError) => { setProblem(e.detail); load(); });
  };
  const reset = () => {
    setProblem(null);
    settingsApi.resetAssistants().then((v) => { setView(v); toast("Back to the recommended models.", true); },
      (e: ApiError) => setProblem(e.detail));
  };

  const row = (agent: string) => view?.agents.find((a) => a.agent === agent) ?? null;
  /* A model's name as people read it ("Claude Sonnet 5"); its id when the list doesn't have it. */
  const modelName = (id: string) => view?.models.find((m) => m.id === id)?.name ?? id;
  return { available: desktop.available, settings: desktop.view, view, problem, row, change, saveAll, reset, unusable, modelName };
}

/* Whether a person moved this assistant off its recommended model or effort (the box's "Your choice" mark). */
export function offRecommended(row: AssistantRow): boolean {
  return row.model !== row.recommended.model || (row.efforts.length > 0 && row.effort !== row.recommended.effort);
}

/*
 * "For all assistants", folded under the Pipeline's boxes: prompt caching, Back to recommended and
 * the batch limits. Only in the desktop app, where these are the person's own choices.
 */
export function ForAllAssistants({ assistants }: { assistants: Assistants }) {
  const { view, settings } = assistants;
  if (!assistants.available || !view || !settings) return null;
  return (
    <details className="card stack for-all-assistants">
      <summary><b>For all assistants</b> <span className="muted small">prompt caching, the recommended models, batches</span></summary>
      <p className="small row-s">
        <select className="select input--sm" aria-label="Anthropic prompt caching" value={view.cache_ttl}
          onChange={(e) => assistants.saveAll({ ...view, cache_ttl: e.target.value })}>
          {view.cache_ttls.map((t) => <option key={t} value={t}>{t === "1h" ? "1 hour" : t === "5m" ? "5 minutes" : t}</option>)}
        </select>
        <span className="muted">Prompt caching (Anthropic models only)</span>
      </p>
      <div><Button size="sm" kind="quiet" onClick={assistants.reset}>Back to recommended</Button>
        <span className="muted small"> Every assistant's model and effort as recommended.</span></div>
      <Batches view={settings} />
    </details>
  );
}

/*
 * An issue run as a batch (agents/batch.py, session 5): how many of its questions' Planners
 * run at once. No spending cap (Michele, 2026-11-01). Saved on leaving the box with a new value.
 */
function Batches({ view }: { view: SettingsView }) {
  const toast = useToast();
  const [runs, setRuns] = useState(String(view.batches.max_runs));
  const [problem, setProblem] = useState<string | null>(null);
  const runsId = useId("batch-runs");
  const save = () => {
    const r = Number(runs);
    if (r === view.batches.max_runs) return;
    setProblem(null);
    settingsApi.setBatches(r).then(() => { reloadSettings(); toast("Saved. It applies to the next question a batch starts.", true); },
      (e) => setProblem((e as ApiError).detail));
  };
  return (
    <section className="stack" aria-labelledby="batches-h">
      <h2 className="t-h3" id="batches-h">Batches</h2>
      <p className="muted small">An issue with several questions can run as a batch: one Planner for each question.</p>
      <div className="card divider-list" style={{ padding: 0 }}>
        <div className="set-row">
          <div><label htmlFor={runsId}><b>Questions at once</b></label><br />
            <span className="muted small">The others wait their turn. Recommended: {view.batches.default_max_runs}.</span></div>
          <input id={runsId} className="input input--sm" style={{ width: "6rem" }} type="number" min={1} max={20} value={runs}
            onChange={(e) => setRuns(e.target.value)} onBlur={save} />
        </div>
      </div>
      {problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
    </section>
  );
}


/* On or off, for an assistant that can be switched off; the others always run. */
export function OnOff({ row, assistants }: { row: AssistantRow; assistants: Assistants }) {
  if (!row.can_switch_off) return <span className="muted small" title="This assistant can't be switched off">Always on</span>;
  return (
    <button type="button" role="switch" aria-checked={row.enabled} className="switch" aria-label={row.name}
      title={row.enabled ? `Switch ${row.name} off: ${row.off_means}` : `Switch ${row.name} on`}
      onClick={() => assistants.change(row.agent, { enabled: !row.enabled })}>
      <span className="switch__track" aria-hidden="true" /><span className="small">{row.enabled ? "On" : "Off"}</span>
    </button>
  );
}

export function ModelPick({ row, assistants }: { row: AssistantRow; assistants: Assistants }) {
  const models = assistants.view?.models ?? [];
  const recommended = models.find((m) => m.id === row.recommended.model)?.name;
  // The model chosen can stop being usable later: its key deleted in Settings › AI keys. Then it says so, in red,
  // instead of looking chosen and fine until a conversation fails (tester, 2026-12-04).
  const current = models.find((m) => m.id === row.model);
  const currentOff = current ? assistants.unusable(current.key) : "";
  return (
    <select className="select input--sm" aria-label={`${row.name}: model`} value={row.model}
      aria-invalid={currentOff ? true : undefined}
      title={currentOff ? `This model ${currentOff}: choose another, or add the key in Settings › AI keys.`
        : row.model !== row.recommended.model && recommended ? `Recommended: ${recommended}` : undefined}
      onChange={(e) => assistants.change(row.agent, { model: e.target.value })}>
      {/* The chosen one stays selectable (it is the value), but says why it won't run. */}
      <ModelOptions models={models} chosen={row.model} off={(m) => assistants.unusable(m.key)} />
    </select>
  );
}

export function EffortPick({ row, assistants }: { row: AssistantRow; assistants: Assistants }) {
  if (!row.efforts.length) return <span className="muted small">no effort setting</span>;
  return (
    <select className="select input--sm" aria-label={`${row.name}: thinking effort`} value={row.effort}
      onChange={(e) => assistants.change(row.agent, { effort: e.target.value })}>
      {row.efforts.map((x) => <option key={x} value={x}>{x}</option>)}
    </select>
  );
}

/* The same three, read-only, for Pipeline › Instructions: changing them is the Pipeline box's job. */
export function OnShown({ row }: { row: AssistantRow }) {
  if (!row.can_switch_off) return <span className="muted small" title="This assistant can't be switched off">Always on</span>;
  return <span className={row.enabled ? "small" : "small muted"}>{row.enabled ? "On" : "Off"}</span>;
}

export function ModelShown({ row, assistants }: { row: AssistantRow; assistants: Assistants }) {
  const recommended = row.model === row.recommended.model;
  return (
    <span className="small" title={recommended ? "The recommended model" : `Recommended: ${assistants.modelName(row.recommended.model)}`}>
      {assistants.modelName(row.model)}
    </span>
  );
}

export function EffortShown({ row }: { row: AssistantRow }) {
  if (!row.efforts.length) return <span className="muted small">no effort setting</span>;
  return <span className="small">{row.effort}</span>;
}
