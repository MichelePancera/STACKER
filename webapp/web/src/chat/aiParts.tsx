/*
 * Small pieces the AI road shares (docs/ui_restructure.md 8.6): whether an AI key is set up,
 * and the two buttons that start an assistant's work from a page, each with its own busy
 * state and the server's refusal in words beside it. They are drawn by NextSteps (as an
 * element: it tells them whether they are the filled one, and their size), so their names
 * come from next/actions.json.
 *
 * Every page that starts a Planner asks useAiReady first and offers the button only when a
 * key is set up: the server refuses without one (422), and a button that can only be
 * refused is a button that does nothing.
 */
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { chatApi, type Command } from "../api";
import { verbLabel } from "../components/nextActions";
import { Button, Icon } from "../components/ui";
import { useDesktopSettings } from "../settings/parts";
import { hrefFor } from "../shell/pages";
import { useCarryOnWithAI } from "../work/carryOn";
import { useBankWorkHere } from "../work/todo";
import { useChat } from "./useChat";

/* Whether some AI key is set up: true, false, or null while it isn't known yet. A key saved in the
   desktop app's Settings counts at once; otherwise the server's word (with the tab's conversation). */
export function useAiReady(): boolean | null {
  const chat = useChat();
  const desktop = useDesktopSettings();
  if (desktop.available === true && desktop.view?.ai.providers.some((p) => p.saved)) return true;
  if (!chat.ready) return null;
  return chat.conversation ? chat.conversation.ai_ready : chat.serverAiReady;
}

/*
 * Said beside a box where one asks the AI, when an account is known to be empty: two testers in a row wrote their wish, sent
 * it, and only then read that nobody would answer (2026-12-29). Read when the box shows and each time a run ends.
 */
export function useEmptyAccounts(): string[] {
  const chat = useChat();
  const [empty, setEmpty] = useState<string[]>([]);
  useEffect(() => {
    let live = true;
    chatApi.aiAccount().then((r) => { if (live) setEmpty(r.empty); }).catch(() => undefined);
    return () => { live = false; };
  }, [chat.live]);
  return empty;
}

export function EmptyAccount({ bank }: { bank: string }) {
  const empty = useEmptyAccounts();
  if (!empty.length) return null;
  return (
    <p className="status-line status-line--warn small" role="status"><Icon name="alert" /><span>
      Your {empty.join(" and ")} account ran out of credit, so the AI can't answer until it is topped up.{" "}
      <Link to={hrefFor("new_question", { bank }, { way: "write" })}>Write a question yourself</Link>: it needs no AI.</span></p>
  );
}

/* The server's refusal, beside the button that was refused. */
function Refusal({ text }: { text: string }) {
  return <span className="field-error small" role="alert"><Icon name="alert" /><span>{text}</span></span>;
}

/*
 * Carry on with the AI (and its other names: Plan it with the AI, Build it with the AI): a Planner
 * on a draft that isn't in the bank yet, in this tab's chat; the page of the question then opens.
 */
export function CarryOnButton({ bank, branch, path, verb = "carry_on_with_ai", kind = "primary", size }: {
  bank: string; branch: string; path: string;
  /* Which name it has here (a verb of next/actions.json). */
  verb?: "carry_on_with_ai" | "plan_with_ai" | "build_with_ai";
  kind?: "primary" | "secondary"; size?: "sm";
}) {
  const carryOn = useCarryOnWithAI();
  // Its conversation goes on already (a batch's question, another tab): the way there, not a refusal (2026-12-28).
  const at = useBankWorkHere(bank).here[branch];
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const start = () => {
    setBusy(true);
    setProblem("");
    carryOn(bank, branch, path).then((refused) => {
      // Once it started, the page of the question has opened: nothing left to show here.
      if (refused) { setProblem(refused); setBusy(false); }
    });
  };
  if (at) return <Button kind={kind} size={size} icon="chat" to={hrefFor("conversation", { bank, sitting: at.sitting })}>{verbLabel("open_it")}</Button>;
  return (
    <span className="row-s">
      <Button kind={kind} size={size} icon="chat" loading={busy} loadingLabel="Starting…" onClick={start}>{verbLabel(verb)}</Button>
      {problem ? <Refusal text={problem} /> : null}
    </span>
  );
}

/* Build it: the AI author builds the plan the Planner and the person agreed (a typed command the server checks). */
export function BuildItButton({ send, kind = "primary", size, asIsFrom }: {
  send: (command: Command) => Promise<string | null>; kind?: "primary" | "secondary"; size?: "sm";
  /* The plan is this found question's, unchanged: the button uses it as it is, and says so. */
  asIsFrom?: string;
}) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const build = () => {
    setBusy(true);
    setProblem("");
    send({ type: "build" }).then((refused) => { setBusy(false); if (refused) setProblem(refused); });
  };
  return (
    <span className="row-s">
      <Button kind={kind} size={size} loading={busy} loadingLabel="Starting…" onClick={build}
        title={asIsFrom ? `Uses “${asIsFrom}” as it is: nothing new is written` : undefined}>{asIsFrom ? "Use it as it is" : verbLabel("build_it")}</Button>
      {problem ? <Refusal text={problem} /> : null}
    </span>
  );
}
