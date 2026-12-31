/*
 * STACK put on this computer by the app (agents/local_stack.py): the one job, kept here and not in a page, so that a person
 * who asked for it at the first start goes on with their questions while it downloads. The shell says how it ended.
 */
import { useEffect, useSyncExternalStore } from "react";
import { ApiError, settingsApi, type Job, type SettingsView } from "../api";
import { Button, Icon, useToast } from "../components/ui";
import { forgetKeptRenders } from "../preview/previewMemory";
import { stackServerChanged } from "../preview/readyQueue";
import { reloadSettings } from "./parts";

interface Going { state: "no" | "running" | "done" | "failed"; says: string; share: number; told: boolean }
let going: Going = { state: "no", says: "", share: 0, told: true };
const watching = new Set<() => void>();
function now(next: Partial<Going>) { going = { ...going, ...next }; watching.forEach((told) => told()); }
export const useStackHere = () => useSyncExternalStore((told) => { watching.add(told); return () => { watching.delete(told); }; }, () => going);

export function putStackHere(): void {
  if (going.state === "running") return;
  now({ state: "running", says: "Starting…", share: 0, told: false });
  const failed = (e: unknown) => now({ state: "failed", says: e instanceof ApiError ? e.detail : String(e) });
  const follow = (job: string) => settingsApi.job(job).then((j: Job) => {
    if (j.state === "running") { now({ says: j.says ?? going.says, share: j.share ?? going.share }); window.setTimeout(() => follow(job), 500); }
    else if (j.state === "failed") now({ state: "failed", says: j.message ?? "It didn't work." });
    else { stackIsAnother(); now({ state: "done", says: "", share: 1 }); }
  }, failed);
  settingsApi.stackHere().then(({ job }) => { void follow(job); }, failed);
}

/* Another STACK may draw a question differently, and answers at another speed: what was kept of the old one goes. */
export function stackIsAnother(): void { forgetKeptRenders(); stackServerChanged(); reloadSettings(); }

/* In the shell: how it ended, wherever the person is by then. */
export function StackHereEnds() {
  const { state, says, told } = useStackHere();
  const toast = useToast();
  useEffect(() => {
    if (told || state === "running" || state === "no") return;
    now({ told: true });
    if (state === "done") toast("STACK is on this computer now: checks take seconds.", true);
    else toast(`STACK isn't on this computer. ${says}`, false);
  }, [state, says, told, toast]);
  return null;
}

export function StackHereProgress() {
  const { state, says, share } = useStackHere();
  if (state === "running") return (
    <div className="stack-s" role="status">
      <span className="checked-bar__track" aria-hidden="true"><span style={{ width: `${Math.max(2, share * 100)}%` }} /></span>
      <span className="small">{says}. You can go on working meanwhile.</span>
    </div>
  );
  return state === "failed" ? <p className="small err" role="alert">{says}</p> : null;
}

/* What each way gives, in as few words as they take (Michele, 2026-12-31). */
export const HERE_SAYS = "Checks in seconds, on every variant, and by themselves while you're away. Works without internet, except the AI.";
export const SHARED_SAYS = "Nothing to download. A server shared with others: slower, needs internet, and checks two variants first.";

/* The first start's choice. The shared one is what the app has already: choosing neither is choosing that. */
export function WhereStackRuns({ view }: { view: SettingsView }) {
  const job = useStackHere();
  if (!view.stack.here.offered || view.stack.is_here) return view.stack.is_here ? <p className="small muted"><span className="ok"><Icon name="check" /></span> STACK is on this computer.</p> : null;
  return (
    <section className="card stack-s where-stack" aria-label="Where STACK checks your questions">
      <p className="small"><b>STACK on this computer</b> <span className="muted">{view.stack.here.download_mb} MB to download, {view.stack.here.disk_mb} MB on disk</span><br />{HERE_SAYS}</p>
      <StackHereProgress />
      {job.state === "running" ? null : <div><Button size="sm" onClick={putStackHere}>Put STACK on this computer</Button></div>}
      <p className="small muted">Without it, IDEMS's server is used. {SHARED_SAYS} You can change this in Settings, STACK.</p>
    </section>
  );
}
