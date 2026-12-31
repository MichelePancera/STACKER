/*
 * In the top bar, once the AI has cost something since the app was opened: how much so far, live, whatever it did it in (a
 * conversation, an analysis, Improve, a set). A press says what this conversation, today and this month cost, and which
 * model is at work, with the way to change it (components/ModelChoice.tsx). It counted the open conversation only for half
 * a day, and Michele, running an analysis, asked where the cost was.
 *
 * Nothing stands here before that: "3 models · $0" was the first thing a new user saw, and it worried (Michele, 2026-12-31).
 * What a question will cost is said where one is started. Desktop only: elsewhere the models are the server's own.
 */
import { useEffect, useRef, useState } from "react";
import { settingsApi } from "../api";
import { useChat } from "../chat/useChat";
import { isLive } from "../chat/conversation";
import { ModelDialog } from "../components/ModelChoice";
import { Button, Icon } from "../components/ui";
import { inCents, modelName, modelsInUse, readModels, useModels } from "../settings/models";

/* This month's spending when the app was opened: kept in the window, so a page loaded again doesn't start from nothing. */
const OPENED_KEY = "stack-authoring.spent-at-opening";
function sinceOpened(month: number): number {
  try {
    const kept = sessionStorage.getItem(OPENED_KEY);
    const before = kept === null ? month : Number(kept);
    const start = before > month ? 0 : before;   // a new month
    if (kept === null || start !== before) sessionStorage.setItem(OPENED_KEY, String(start));
    return month - start;
  } catch { return 0; }
}

export function ModelAndCost() {
  const chat = useChat();
  const view = useModels();
  const [spent, setSpent] = useState<{ today: number; month: number } | null>(null);
  const [open, setOpen] = useState(false);
  const [changing, setChanging] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const working = isLive(chat.sitting?.state ?? null) && chat.sitting?.state?.state !== "waiting_for_user";
  const conversation = (chat.sitting?.events ?? []).reduce((sum, e) => sum + (e.kind === "cost" ? Number(e.details?.cost_usd ?? 0) : 0), 0);

  // A model changed by words in the chat ("/model"): read again (settings/assistants.tsx).
  const changed = (chat.sitting?.events ?? []).filter((e) => e.event === "model_changed").length;
  useEffect(() => { if (changed) readModels(); }, [changed]);
  const on = !!view;
  useEffect(() => {
    if (!on) return;
    const read = () => { if (!document.hidden) settingsApi.spending().then(setSpent, () => undefined); };   // it reads only the lines added since
    read();
    const timer = window.setInterval(read, open ? 3000 : 6000);
    return () => window.clearInterval(timer);
  }, [on, open]);
  useEffect(() => {
    if (!open) return;
    const away = (e: Event) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !box.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", away);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", away); };
  }, [open]);

  const soFar = Math.max(spent ? sinceOpened(spent.month) : 0, conversation);
  if (!view || !(soFar > 0)) return changing ? <ModelDialog onClose={() => setChanging(false)} /> : null;
  return (
    <div className="popover-anchor" ref={box}>
      <button type="button" className={working ? "model-chip is-working" : "model-chip"} aria-expanded={open} onClick={() => setOpen(!open)}
        title="What the AI has cost since you opened the app" aria-label={`The AI has cost ${inCents(soFar)} since you opened the app`}>
        <span className="model-chip__cost">{inCents(soFar)}</span><span>so far</span><Icon name="chev-down" />
      </button>
      {open ? (
        <div className="menu menu--right model-panel stack-s" role="dialog" aria-label="What it costs">
          <dl className="model-panel__spent">
            <dt>Since you opened the app</dt><dd>{inCents(soFar)}</dd>
            {conversation > 0 ? <><dt>This conversation</dt><dd>{inCents(conversation)}</dd></> : null}
            <dt>Today</dt><dd>{spent ? inCents(spent.today) : "…"}</dd><dt>This month</dt><dd>{spent ? inCents(spent.month) : "…"}</dd>
          </dl>
          <p className="small muted">You pay the AI provider. This is counted here, from its prices: the bill is the provider's.</p>
          <p className="small">{modelsInUse(view).map((m) => modelName(view, m)).join(", ")}</p>
          <div><Button size="sm" onClick={() => { setOpen(false); setChanging(true); }}>Change the model</Button></div>
        </div>
      ) : null}
      {changing ? <ModelDialog onClose={() => setChanging(false)} /> : null}
    </div>
  );
}
