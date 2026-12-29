/*
 * Pipeline › Instructions and Pipeline › Reference pages (issue #13; the plan of 2026-10-15,
 * docs/rule_sorting_draft.md; the Agents page until the restructure of 2026-10-30):
 *
 *   /agents?agent=planner&part=planner/3_talk.md      Instructions
 *   /agents?agent=documentation&page=...              Reference pages (pages/DocumentationPanel.tsx)
 *
 * The two are tabs of the Pipeline area, drawn by the shell (shell/pages.json "areas"); the
 * address's ?agent= says which one is on screen.
 *
 * Instructions: what each assistant is told, part by part, exactly as the files in
 * definitions/agents/ hold it (agents/definitions.py): the page lists whatever parts the folder
 * has, so a new split shows here with no change to this page. Any part can be changed for
 * yourself: your copy is kept on this computer and the assistant reads it instead of the app's,
 * in every bank; the "Your copy · differs from the default · Back to default" mark (DefaultChip)
 * takes it away. A part left blank is switched off. Each part downloads and uploads as a text file.
 * Above the parts, every assistant in one table with its role line, and whether it is on, its
 * model and its thinking effort, read-only: they are changed on the Pipeline page only
 * (docs/ui_restructure.md 9 Q3; the table still shows them side by side, Michele 2026-10-23).
 * A name opens its parts. The table lists the pipeline in use's assistants (agents/pipelines.py,
 * 2026-11-02), as the Pipeline page does; another one's still opens from its address.
 *
 *   /agents?agent=planner&pipeline=my_deep            the same, in a pipeline of the person's own (2026-12-29)
 *
 * There a copy is that pipeline's: its assistants read it, and no other's. Kept in the pipeline's folder.
 */
import { useCallback, useEffect, useRef, useState, type ChangeEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { api, ApiError, type AgentInstructions, type AgentPart } from "../api";
import { useBanks } from "../bankData";
import { DefaultChip } from "../components/DefaultChip";
import { Badge, BackLink, Button, Dialog, ErrorCard, Icon, SkeletonRows, useToast } from "../components/ui";
import { useChat, useScreen } from "../chat/useChat";
import { LeaveDialog } from "../shell/LeaveDialog";
import { useLeaveGuard } from "../shell/leaveGuard";
import { useKeptTexts } from "../shell/useTyped";
import { hrefFor, useLastBank } from "../shell/pages";
import { DocumentationPanel } from "./DocumentationPanel";
import { EffortShown, ModelShown, OnShown, useAssistants } from "../settings/assistants";
import { APP_NAME } from "../shell/appName";

/* A part's address in the page: its path, which is also where its file lives. */
const partHref = (agent: string, path: string, pipeline: string) =>
  hrefFor("agents", {}, pipeline ? { agent, part: path, pipeline } : { agent, part: path });

/* "STACK: Question text" -> ["STACK", "Question text"]; a part outside a folder has no group. */
const splitName = (name: string): [string, string] => {
  const at = name.lastIndexOf(": ");
  return at < 0 ? ["", name] : [name.slice(0, at), name.slice(at + 2)];
};

/* The drafts without one part's. */
const without = (drafts: Record<string, string>, path: string) => Object.fromEntries(Object.entries(drafts).filter(([p]) => p !== path));

/* The file a part downloads as: "planner-3_talk.md" (its path, flattened). */
const fileName = (path: string) => path.replace(/\//g, "-");

export function AgentsPage() {
  const [params, setParams] = useSearchParams();
  const [agents, setAgents] = useState<AgentInstructions[] | null>(null);
  const [inUse, setInUse] = useState<string[] | null>(null);
  // One of the person's own pipelines, when its instructions are the ones on screen: its name in the address, its title.
  const pipeline = params.get("pipeline") ?? "";
  const [title, setTitle] = useState("");
  const [failure, setFailure] = useState<ApiError | null>(null);
  // Unsaved text per part path; a part not in here shows what the assistant reads.
  const [drafts, setDrafts] = useKeptTexts(`instructions|${pipeline}`);
  // The text each draft started from: Save sends it, so a change made meanwhile (an assistant's,
  // from the chat) is refused rather than overwritten unseen.
  const [openedFrom, setOpenedFrom] = useKeptTexts(`instructions from|${pipeline}`);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [resetting, setResetting] = useState<AgentPart | null>(null);
  const upload = useRef<HTMLInputElement>(null);
  const show = useToast();
  const assistants = useAssistants();

  const load = useCallback(() => {
    api.agents(pipeline).then((r) => {
      const own = r.pipelines.find((p) => p.name === pipeline && !p.ours);
      setFailure(null);
      setAgents(r.agents);
      setInUse((own ?? r.pipeline).agents);
      setTitle(own?.title ?? "");
    }, (e: ApiError) => setFailure(e));
  }, [pipeline]);
  useEffect(load, [load]);
  // An assistant changed the person's copy of a part from the chat: read the parts again
  // (a part being edited keeps its draft; its Save then refuses to overwrite the change unseen).
  const chat = useChat();
  const changedFromChat = chat.sitting?.events.filter((e) => e.event === "instructions_changed").length ?? 0;
  useEffect(() => { if (changedFromChat) load(); }, [changedFromChat, load]);
  // The Reference pages tab (pages/DocumentationPanel.tsx) shares this page's address.
  const docs = params.get("agent") === "documentation";
  useEffect(() => { document.title = `${docs ? "Reference pages" : "Instructions"} · ${APP_NAME}`; }, [docs]);
  // Rules, the Pipeline's other tab, in the last bank opened (its address needs a bank).
  const { banks } = useBanks();
  const bank = useLastBank(banks);
  const [docsDirty, setDocsDirty] = useState(false);
  const agent = agents?.find((a) => a.agent === params.get("agent")) ?? agents?.[0];
  const part = agent?.parts.find((p) => p.path === params.get("part")) ?? agent?.parts[0];
  const draft = part ? drafts[part.path] ?? part.text : "";
  // Changed here: this pipeline's own words when one is on screen, else the person's copy.
  const isOwn = (p: AgentPart) => (pipeline ? p.whose === "pipeline" : p.changed);
  const unsaved = (p: AgentPart) => drafts[p.path] !== undefined && drafts[p.path] !== p.text;
  // A reference page's draft counts only while its tab is on screen (leaving the tab drops it).
  const dirty = !!agents?.some((a) => a.parts.some(unsaved)) || (docs && docsDirty);
  // Leaving with unsaved changes asks first (shell/leaveGuard.tsx). The assistants' parts keep their
  // drafts across this page's tabs; an open reference page loses its draft when another page or tab
  // is opened, so that asks too.
  const docsDirtyNow = docs && docsDirty;
  const guard = useLeaveGuard(dirty, (from, to) => {
    if (from.pathname !== to.pathname) return false;
    if (!docsDirtyNow) return true;
    const a = new URLSearchParams(from.search), b = new URLSearchParams(to.search);
    return b.get("agent") === "documentation" && a.get("page") === b.get("page");
  });
  // The assistants are told which part is open (agents/app_service.py), with the person's next message.
  useScreen({ page: "agents", title: !docs && agent && part ? `${agent.name}: ${part.name}` : undefined, unsaved: dirty });

  // An answer from the server replaces one assistant; the part just saved or reset drops its draft.
  const replace = (next: AgentInstructions, saved: string) => {
    setAgents((all) => all?.map((a) => (a.agent === next.agent ? next : a)) ?? null);
    setDrafts((d) => without(d, saved));
    setOpenedFrom((o) => without(o, saved));
  };

  const setDraft = (text: string) => {
    if (!part) return;
    setProblem(null);
    setOpenedFrom((o) => (part.path in o ? o : { ...o, [part.path]: part.text }));
    setDrafts((d) => ({ ...d, [part.path]: text }));
  };

  const save = () => {
    if (!agent || !part || !unsaved(part)) return;
    setBusy(true);
    setProblem(null);
    api.saveAgentPart(agent.agent, part.path, draft, openedFrom[part.path] ?? part.text, pipeline).then((next) => {
      replace(next, part.path);
      const now = next.parts.find((p) => p.path === part.path);
      show(pipeline ? (now && isOwn(now) ? `${part.name}: saved in ${title}.` : `${part.name} is as in every other pipeline again.`)
        : now?.changed ? `${part.name}: your copy is saved. ${agent.name} reads it from now on.` : `${part.name} is the app's again.`, true);
    }, (e: ApiError) => setProblem(e.detail)).finally(() => setBusy(false));
  };

  const reset = (p: AgentPart) => {
    if (!agent) return;
    setResetting(null);
    api.resetAgentPart(agent.agent, p.path, pipeline).then((next) => { replace(next, p.path); show(`${p.name} is back to ${pipeline ? "what the others read" : "the app's"}.`, true); },
      (e: ApiError) => setProblem(e.detail));
  };

  const downloadPart = () => {
    if (!part) return;
    const url = URL.createObjectURL(new Blob([draft.endsWith("\n") ? draft : draft + "\n"], { type: "text/markdown" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = fileName(part.path);
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
  };

  // An uploaded file replaces the text on screen; nothing is kept until Save.
  const uploaded = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    file.text().then((text) => { setDraft(text.replace(/\r\n/g, "\n")); show(`${file.name} is in the editor. Save to keep it.`, true); });
  };

  // Ctrl+S saves the part on screen; leaving with unsaved changes asks the browser to check first.
  const saveRef = useRef(save);
  useEffect(() => { saveRef.current = save; });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); if (!busy) saveRef.current(); }
    };
    const onLeave = (e: BeforeUnloadEvent) => { if (dirty) e.preventDefault(); };
    window.addEventListener("keydown", onKey);
    window.addEventListener("beforeunload", onLeave);
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener("beforeunload", onLeave); };
  }, [busy, dirty]);

  // The placeholders this part holds, said in plain words under the editor.
  const kept = agent && part ? Object.entries(agent.placeholders).filter(([name]) => part.default.includes(`{${name}}`)) : [];

  return (
    <div className="page stack-l">
      {title ? <BackLink to={hrefFor("pipeline", {}, { view: pipeline })} label={title} always /> : <BackLink to="/" label="Overview" />}
      <div className="page-head">
        <div className="page-head__title">
          <h1 className="t-h1">{docs ? "Reference pages" : title ? `Instructions in ${title}` : "Instructions"}</h1>
          {docs ? null : title ? (
            <p className="muted prose">What each assistant is told when <b>{title}</b> is the one working. What you change here
              is kept in it, goes with it when you save it as a file, and changes no other way of working.</p>
          ) : (
            <p className="muted prose">What each assistant is told, part by part. Change any part for yourself: your copy is
              kept on this computer, and the assistant reads it instead of the app's, in every bank. Back to default undoes
              it. A part left blank is switched off. Your rules and each bank's rules come after these:
              {" "}{bank ? <Link to={hrefFor("rules", { bank })}>Rules</Link> : "Rules"}.</p>
          )}
        </div>
      </div>

      {/* Reference pages reads its own list: it doesn't wait for the assistants'. */}
      {docs ? <DocumentationPanel onUnsaved={setDocsDirty} /> : null}

      {!docs && failure ? <ErrorCard title="We couldn't read the assistants' instructions." safe={<>{failure.detail}</>}
        actions={<Button size="sm" onClick={() => { setFailure(null); load(); }}>Try again</Button>} /> : null}
      {!docs && !agents && !failure ? <SkeletonRows n={4} /> : null}

      {!docs && agents && agent ? (
        <>
          <AssistantsTable agents={inUse ? agents.filter((a) => inUse.includes(a.agent) || a.agent === agent.agent) : agents}
            current={agent.agent} assistants={assistants}
            unsaved={(a) => a.parts.some(unsaved)}
            own={isOwn} pipelines={!!title}
            open={(id) => { setProblem(null); setParams(pipeline ? { agent: id, pipeline } : { agent: id }, { replace: true }); }} />

          <div className="stack-s">
            <h2 className="t-h2">{agent.name}'s instructions</h2>
            <p className="muted"><b>{agent.name}</b> · {agent.role}</p>
          </div>
          <div className="settings">
            <nav className="settings-nav agents-parts" aria-label={`${agent.name}'s instructions`}>
              {agent.parts.map((p, i) => {
                const [group, short] = splitName(p.name);
                const newGroup = group && group !== splitName(agent.parts[i - 1]?.name ?? "")[0];
                return (
                  <span key={p.path} className="agents-parts__item">
                    {newGroup ? <span className="agents-parts__group">{group}</span> : null}
                    <Link to={partHref(agent.agent, p.path, pipeline)} replace aria-current={p.path === part?.path ? "page" : undefined}
                      className={group ? "agents-parts__in-group" : undefined} onClick={() => setProblem(null)}>
                      <span>{short}</span>
                      {!p.text.trim() ? <span className="muted small"> off</span> : null}
                      {isOwn(p) ? <Badge tone="accent" plain>{title ? "its own" : "yours"}</Badge> : null}
                      {unsaved(p) ? <><span className="rules-tab__dot" aria-hidden="true" /><span className="sr-only">, not saved</span></> : null}
                    </Link>
                  </span>
                );
              })}
            </nav>

            {part ? (
              <section className="set-section card card--pad-l" aria-labelledby="part-h">
                <div className="spread">
                  <h2 className="t-h3" id="part-h">{part.name}</h2>
                  {isOwn(part) ? <DefaultChip changed onReset={() => setResetting(part)} busy={busy} label={title ? "This pipeline's" : undefined} />
                    : <Badge plain>{part.changed ? "Your copy" : "The app's"}</Badge>}
                </div>
                <p className="hint">
                  {title ? (isOwn(part) ? <>{agent.name} reads these words in {title} only.</>
                    : <>{agent.name} reads what it reads everywhere. Change it and save, for {title} only.</>)
                    : part.changed ? <>{agent.name} reads your copy of this part, in every bank.</>
                    : <>{agent.name} reads the app's text. Change it and save to keep your own copy.</>}
                  {!draft.trim() ? <> <b>Blank: switched off.</b> {agent.name} won't get this part.</> : null}
                </p>
                <label className="sr-only" htmlFor="part-text">{part.name}</label>
                <textarea id="part-text" className="textarea textarea--code rules-text agents-part-text" rows={22} spellCheck={false}
                  value={draft} disabled={busy} onChange={(e) => setDraft(e.target.value)} />
                {kept.length ? (
                  <p className="hint">{kept.map(([name, what]) => <span key={name}>Keep <code>{`{${name}}`}</code>: the app puts {what} there. </span>)}</p>
                ) : null}
                {problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
                <div className="spread">
                  <div className="btn-group">
                    <Button size="sm" kind="quiet" icon="download" onClick={downloadPart}>Download</Button>
                    <Button size="sm" kind="quiet" icon="upload" onClick={() => upload.current?.click()}>Upload…</Button>
                    <input ref={upload} type="file" accept=".md,.txt,text/plain,text/markdown" hidden onChange={uploaded} />
                  </div>
                  <div className="btn-group">
                    {unsaved(part) ? <Button kind="quiet" disabled={busy}
                      onClick={() => { setProblem(null); setDrafts((d) => without(d, part.path)); setOpenedFrom((o) => without(o, part.path)); }}>Discard changes</Button> : null}
                    <Button kind="primary" disabled={!unsaved(part)} loading={busy} loadingLabel="Saving…" onClick={save}>Save</Button>
                  </div>
                </div>
                <p className="muted small">{unsaved(part) ? "Not saved yet." : isOwn(part) ? (title ? `Saved in ${title}.` : "Saved: your copy.") : part.changed ? "Your copy." : "The app's text."}
                  {" "}File: <code>definitions/agents/{part.path}</code></p>
              </section>
            ) : null}
          </div>
        </>
      ) : null}

      <LeaveDialog guard={guard} />
      {resetting ? (
        <Dialog alert title={title ? `Put ${resetting.name} back to what the others read?` : `Put ${resetting.name} back to the app's?`} onClose={() => setResetting(null)}
          foot={<><Button onClick={() => setResetting(null)}>Cancel</Button><Button kind="danger" onClick={() => reset(resetting)}>Back to default</Button></>}>
          <p>{title ? <>{title}'s words for this part are deleted, and {agent?.name} reads there what it reads everywhere.</>
            : <>Your copy of this part is deleted and {agent?.name} reads the app's text again.</>} Download your copy first if you
            may want it back.</p>
        </Dialog>
      ) : null}
    </div>
  );
}

/*
 * Every assistant in one row each: its name (a click opens its parts below) with its role line,
 * whether it is on, its model and its thinking effort, read-only (the desktop app's; elsewhere the
 * server's .env sets them): they are changed in the assistant's box on the Pipeline page. Then how
 * many of its parts are your own copy.
 */
function AssistantsTable({ agents, current, assistants, unsaved, own, pipelines, open }: {
  own: (p: AgentPart) => boolean; pipelines: boolean;
  agents: AgentInstructions[]; current: string; assistants: ReturnType<typeof useAssistants>;
  unsaved: (a: AgentInstructions) => boolean; open: (agent: string) => void;
}) {
  // In a pipeline of the person's own, its boxes have their models: the usual ones here would mislead.
  const shown = assistants.available === true && !pipelines;
  const dot = <><span className="rules-tab__dot" aria-hidden="true" /><span className="sr-only">, not saved</span></>;
  return (
    <div className="stack-s">
      {assistants.available === false && !pipelines ? <p className="muted small">Models and efforts: as this server's .env sets them.</p>
        : shown ? <p className="muted small">Whether each one is on, its model and its thinking effort are changed in its box
          on the <Link to={hrefFor("pipeline")}>Assistants page</Link>.</p> : null}
      {assistants.problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{assistants.problem}</span></p> : null}
      <div className="card agents-table-wrap">
        <table className="agents-table">
          <thead>
            <tr>
              <th scope="col">Assistant</th>
              {shown ? <><th scope="col">On</th><th scope="col">Model</th><th scope="col">Thinking effort</th></> : null}
              <th scope="col">Instructions</th>
            </tr>
          </thead>
          <tbody>
            {agents.map((a) => {
              const row = assistants.row(a.agent);
              const off = row ? !row.enabled : false;
              const mine = a.parts.filter(own).length;
              return (
                <tr key={a.agent} className={[a.agent === current ? "is-current" : "", off ? "is-off" : ""].join(" ")}>
                  <th scope="row">
                    <button type="button" className="agents-table__name" aria-current={a.agent === current ? "true" : undefined}
                      onClick={() => open(a.agent)}>{a.name}</button>
                    <span className="muted small agents-table__role">{off ? <>Off: {a.off_means}</> : a.role}</span>
                  </th>
                  {shown ? (row ? <>
                    <td><OnShown row={row} /></td>
                    <td><ModelShown row={row} assistants={assistants} /></td>
                    <td><EffortShown row={row} /></td>
                  </> : <td colSpan={3}><span className="spinner" aria-hidden="true" /></td>) : null}
                  <td>
                    {/* Each Edit says whose instructions it opens: a list of bare "Edit"s, shifting as one became
                        "Open below", sent a blind tester to the wrong assistant twice (2026-10-31). */}
                    <Button size="sm" kind={a.agent === current ? "secondary" : "quiet"} onClick={() => open(a.agent)}
                      label={a.agent === current ? `${a.name}: open below` : `Edit ${a.name}'s instructions`}>
                      {a.agent === current ? "Open below" : "Edit"}
                    </Button>
                    {mine ? <span className="muted small"> {mine} {pipelines ? "its own" : "yours"}</span> : null}
                    {unsaved(a) ? dot : null}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
