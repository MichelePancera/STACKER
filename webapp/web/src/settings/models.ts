/*
 * The assistants' models as every page shows them, read once and kept in step: the line under "How should it work?", the
 * dialog that changes the model (components/ModelChoice.tsx), the cost in the top bar (shell/ModelAndCost.tsx) and the
 * Assistants page. Null until read, without an AI key, and in a browser, where the models are the server's own.
 */
import { useEffect, useSyncExternalStore } from "react";
import { settingsApi, type AssistantsView } from "../api";
import { useDesktopSettings } from "./parts";

let view: AssistantsView | null = null;
let readFor = "";
const heard = new Set<() => void>();

export function tellModels(next: AssistantsView): void {
  view = next;
  heard.forEach((tell) => tell());
}

export function readModels(): void {
  settingsApi.assistants().then(tellModels, () => { readFor = ""; });
}

export function useModels(): AssistantsView | null {
  const desktop = useDesktopSettings();
  const keys = (desktop.view?.ai.providers ?? []).filter((p) => p.saved).map((p) => p.env).join(",");
  const now = useSyncExternalStore((tell) => { heard.add(tell); return () => { heard.delete(tell); }; }, () => view);
  useEffect(() => {
    if (!keys || readFor === keys) return;   // a key saved or deleted changes what is recommended
    readFor = keys;
    readModels();
  }, [keys]);
  return desktop.available && keys ? now : null;
}

/* "2¢", "$1.45", "under 1¢": what a question or a conversation cost. */
export function inCents(usd: number): string {
  return usd <= 0 ? "nothing" : usd < 0.005 ? "under 1¢" : usd < 0.995 ? `${Math.round(usd * 100)}¢` : `$${usd.toFixed(2)}`;
}

/* What changing questions with the AI usually costs on the models chosen, said beside the button that starts it: " It costs about 6¢ for these 3." */
export function useImproveCost(): (many: number) => string {
  const usual = useModels()?.typical.improve?.usd;
  return (many) => (usual === undefined || !many ? "" : ` It costs ${usual * many < 0.005 ? "" : "about "}${inCents(usual * many)}${many > 1 ? ` for these ${many}` : ""}.`);
}

export const modelName = (all: AssistantsView, id: string) => all.models.find((m) => m.id === id)?.name ?? id;
/* The models at work now, by name, each once. */
export const modelsInUse = (all: AssistantsView) => [...new Set(all.agents.filter((a) => a.enabled).map((a) => a.model))];
