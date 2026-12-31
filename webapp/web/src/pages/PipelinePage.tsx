/*
 * The pipeline (Michele, 2026-10-23): every assistant as a box, the arrows of who passes work to
 * whom, and in each box whether it is on, its model and its thinking effort, changed right there
 * (settings/assistants.tsx). This is the one place to change them (docs/ui_restructure.md 9 Q3):
 * Pipeline › Instructions shows them read-only. A box moved off its recommended model or effort
 * carries the "Your choice · differs from the default · Back to default" mark (DefaultChip).
 * A box's name opens its instructions. The Pipeline area's tabs are drawn by the shell.
 *
 *   /pipeline
 *
 * The arrows come from each agent's agent.json (`hands_to`, agents/agent_registry.py): they say
 * how the code passes work along, and are not edited here yet (the editable pipeline, issue #27).
 * Since 2026-11-02 there are several pipelines (agents/pipelines.py): the page shows the one in
 * use, its assistants in its own order and only the arrows among them (the server works them out).
 * Since 2026-11-09 (Michele: "I want to be able to visualize and use small steps in our app ... and
 * visualize the pipeline") a tab for each pipeline shows any of them (?view=<name>, so a link opens
 * it), the one in use marked, with Use this one in the desktop app (PIPELINE in settings.env), and
 * under the graph How it works: how it plans and how it builds, step by step in words, and the code
 * tools between the assistants, none of which a box can show (agents/pipelines.py's view).
 * Layout, left to right (Michele, 2026-11-05: top to bottom showed one or two boxes at a time): an
 * arrow to an agent later in the pipeline's order goes right, to the next column, or over the top
 * when it skips a column; one to an earlier agent goes back underneath. Each box is put in the
 * column after everything that hands work on to it. The graph is drawn roomy, wider than the page,
 * on a canvas the wheel zooms and a drag moves (Canvas, below).
 * Since 2026-11-26 (issue #66, Michele: show "which deterministic code is happening" on the arrows,
 * and where the person comes in, without crowding the graph): a box or an arrow with code on it, or a
 * moment of the person's, carries one small mark (the number of code steps, and a person when the run
 * waits for you or you can step in there); the mark opens a side panel with that place's steps, in
 * groups, each with its kind, and the moments with what you can do. All of it comes from the list the
 * build runs (agents/pipeline_steps.py), never from words written here.
 * Since 2026-12-29 any pipeline can be copied, and the copy changed right here, saved as a file and brought in
 * elsewhere (pages/MyPipeline.tsx, agents/my_pipelines.py): in one of the person's own, a box's switch, model and
 * effort are that pipeline's, and so are the instructions its name opens.
 * Since 2026-12-31 it opens as a list, a row for each assistant with what it does and its model: six curious testers of six
 * were lost in the drawing ("a wall of jargon", "for nerds"). As a diagram, one press away and remembered, is the rest: the
 * graph with its marks, How it works, and who passes what.
 */
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type PointerEvent, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { api, ApiError, pipelineApi, settingsApi, type AgentInstructions, type AssistantModel, type PipelineBlock, type PipelineInUse, type PipelinePlace,
  type PipelineView } from "../api";
import { DefaultChip } from "../components/DefaultChip";
import { pickMode } from "../components/Modes";
import { verbLabel } from "../components/nextActions";
import { CheckListBox } from "./CheckListEditor";
import { BringIn, OwnPicks, OwnSettings, OwnWords, PipelineActions, TheirPicks, type ChangeIt } from "./MyPipeline";
import { StepCodeBox } from "./StepCodeEditor";
import { BackLink, Badge, Button, ErrorCard, Icon, IconButton, SkeletonRows } from "../components/ui";
import { useChat, useScreen } from "../chat/useChat";
import { hrefFor } from "../shell/pages";
import { EffortPick, ForAllAssistants, ModelPick, OnOff, offRecommended, useAssistants, type Assistants } from "../settings/assistants";
import { APP_NAME } from "../shell/appName";

type Arrow = { from: string; to: string; what: string; kind: "next" | "skip" | "back" };

/* Each agent's column, and each arrow's kind: the agents come in pipeline order (the registry's). */
function layOut(agents: AgentInstructions[]) {
  const index = new Map(agents.map((a, i) => [a.agent, i]));
  const col = new Map<string, number>(agents.map((a) => [a.agent, 0]));
  agents.forEach((a) => a.hands_to.forEach(({ to }) => {
    if ((index.get(to) ?? -1) > index.get(a.agent)!) col.set(to, Math.max(col.get(to)!, col.get(a.agent)! + 1));
  }));
  const arrows: Arrow[] = agents.flatMap((a) => a.hands_to.map(({ to, what }) => {
    const later = (index.get(to) ?? -1) > index.get(a.agent)!;
    const kind: Arrow["kind"] = !later ? "back" : col.get(to)! - col.get(a.agent)! > 1 ? "skip" : "next";
    return { from: a.agent, to, what, kind };
  }));
  const cols: AgentInstructions[][] = [];
  agents.forEach((a) => { (cols[col.get(a.agent)!] ??= []).push(a); });
  // An arrow back from a box with another under it goes down their right side: room for it there.
  const aside = arrows.some((a) => a.kind === "back" && cols[col.get(a.from)!].at(-1)?.agent !== a.from);
  return { cols: cols.filter(Boolean), arrows, aside };
}

// The arrows that go round, above and below the boxes: a lane each, this far apart, with its words on it.
const LANE = 22;

type Drawn = { d: string; off: boolean; title: string };
// A mark on an arrow (issue #66): where it is drawn, and the place ("from>to") it opens.
type Mark = { x: number; y: number; at: string };
// "above": the words sit just over their arrow; "center": on it, or between the arrows they share.
// A width wraps them, to fit between two columns.
type Words = { x: number; y: number; text: string; align: "center" | "above"; width?: number };

/* The pipeline's own assistants, in its order, each with the arrows the pipeline has from it. */
function inPipeline(agents: AgentInstructions[], pipeline: PipelineView): AgentInstructions[] {
  return pipeline.agents.flatMap((name) => {
    const agent = agents.find((a) => a.agent === name);
    if (!agent) return [];
    return [{ ...agent, hands_to: pipeline.arrows.filter((a) => a.from === name).map(({ to, what }) => ({ to, what })) }];
  });
}

const DRAWN = "assistants-as-diagram";
const drawnLast = () => { try { return localStorage.getItem(DRAWN) === "yes"; } catch { return false; } };

type Loaded = { agents: AgentInstructions[]; inUse: PipelineInUse; all: PipelineView[]; problem: string; models: AssistantModel[] };

export function PipelinePage() {
  const [params, setParams] = useSearchParams();
  const [data, setData] = useState<Loaded | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [choosing, setChoosing] = useState(false);
  const [chooseProblem, setChooseProblem] = useState("");
  // The place whose side panel is open: a box ("author") or an arrow ("author>planner"), issue #66.
  const [opened, setOpened] = useState<string | null>(null);
  // A link to a step (the chat's See it) opens in the diagram, where the steps are.
  const [drawn, setDrawn] = useState(() => drawnLast() || params.has("step") || params.has("list"));
  const draw = (yes: boolean) => { setDrawn(yes); setOpened(null); try { localStorage.setItem(DRAWN, yes ? "yes" : ""); } catch { /* it opens as a list next time */ } };
  const assistants = useAssistants();
  // The instructions counted in the boxes are the shown pipeline's own, when it has some.
  const viewed = params.get("view") ?? "";
  const load = useCallback(() => {
    api.agents(viewed).then((r) => {
      setFailure(null);
      setData({ agents: r.agents, inUse: r.pipeline, all: r.pipelines ?? [], problem: r.pipelines_problem ?? "", models: r.models ?? [] });
    }, (e: ApiError) => setFailure(e));
  }, [viewed]);
  useEffect(load, [load]);
  // A part changed from the chat changes a box's "yours" count.
  const chat = useChat();
  const changedFromChat = chat.sitting?.events.filter((e) => e.event === "instructions_changed").length ?? 0;
  useEffect(() => { if (changedFromChat) load(); }, [changedFromChat, load]);
  useScreen({ page: "pipeline" });
  useEffect(() => { document.title = `Assistants · ${APP_NAME}`; }, []);

  // The pipeline shown: the one ?view= names (a link to it), else the one in use.
  const inUse = data?.inUse ?? null;
  const shown: PipelineView | null = data ? (data.all.find((p) => p.name === viewed) ?? data.inUse) : null;
  const agents = data && shown ? inPipeline(data.agents, shown) : null;
  const show = (name: string) => {
    setChooseProblem("");
    setOpened(null);
    setParams({ view: name }, { replace: true });
  };
  // Use this one: new questions plan and build with it (the desktop app keeps it in settings.env, a browser's server in my_pipelines/in_use.txt).
  // It is picked wherever something is asked of the AI too (components/Modes.tsx): "use this one" and then
  // choosing it again beside the box would be the same thing said twice.
  const use = async (name: string) => {
    setChoosing(true);
    setChooseProblem("");
    try {
      await (assistants.available ? settingsApi.setPipeline : settingsApi.usePipeline)(name);
      pickMode(name);
      load();
    } catch (e) {
      setChooseProblem((e as ApiError).detail);
    } finally {
      setChoosing(false);
    }
  };
  // A change to one of the person's own: what the server kept takes its place; a refusal says why and changes nothing.
  const change: ChangeIt = async (changes) => {
    if (!shown) return;
    setChooseProblem("");
    try {
      const kept = await pipelineApi.change(shown.name, changes);
      setData((d) => d && { ...d, all: d.all.map((p) => (p.name === kept.name ? kept : p)), inUse: d.inUse.name === kept.name ? { ...kept, problem: "" } : d.inUse });
    } catch (e) {
      setChooseProblem((e as ApiError).detail);
    }
  };

  const on = (agent: string) => shown?.assistants[agent]?.on ?? assistants.row(agent)?.enabled ?? true;
  const name = (agent: string) => agents?.find((a) => a.agent === agent)?.name ?? agent;
  const plan = agents ? layOut(agents) : null;
  // The code and the moments on each box and arrow (agents/pipeline_steps.py's view).
  const places = new Map((shown?.steps?.places ?? []).map((p) => [p.at, p]));
  const openedPlace = opened ? places.get(opened) ?? null : null;
  // ?step=<name> or ?list=<name> (the chat's See it, after an assistant changed a list): that step's panel opens.
  const wantedStep = params.get("step"), wantedList = params.get("list");
  useEffect(() => {
    if (!shown?.steps || (!wantedStep && !wantedList)) return;
    const found = shown.steps.places.find((p) => p.groups.some((g) => g.steps.some((s) =>
      s.name === wantedStep || s.lists.some((l) => l.name === wantedList))));
    if (found) { setDrawn(true); setOpened(found.at); }
  }, [shown, wantedStep, wantedList]);
  const placeName = (at: string) => at.includes(">") ? at.split(">").map(name).join(" → ") : name(at);
  const skips = plan?.arrows.filter((a) => a.kind === "skip").length ?? 0;
  const backs = plan?.arrows.filter((a) => a.kind === "back").length ?? 0;

  return (
    <div className="page stack-l">
      <BackLink to="/" label="Overview" />
      <div className="page-head">
        <div className="page-head__title">
          <h1 className="t-h1">Assistants</h1>
          {/* The boxes have their switch, model and effort only in the desktop app (the walk round of 2026-10-30:
              on the web the intro promised controls no box showed). */}
          <p className="muted prose">Who works on your questions. It works as it is: change something only if you want to.
            {assistants.available ? <> Each has its AI model, how hard it thinks, and some a switch: new conversations use what you choose.</> : null}
            {" "}Press a name to read or change what that assistant is told. Rules they all follow are under <b>Rules</b>, above.
            {assistants.available === false ? <> Their models and thinking efforts are set by this server's .env file.</> : null}</p>
          {inUse?.problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{inUse.problem} These are ours.</span></p> : null}
        </div>
      </div>

      {failure ? <ErrorCard title="We couldn't read the assistants." safe={<>{failure.detail}</>}
        actions={<Button size="sm" onClick={() => { setFailure(null); load(); }}>Try again</Button>} /> : null}
      {!agents && !failure ? <SkeletonRows n={5} /> : null}
      {assistants.problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{assistants.problem}</span></p> : null}

      {data && shown && inUse ? (
        <section className="stack-s" aria-label="Pipelines">
          {/* A tab per pipeline (ours first): any of them can be looked at; the one in use is marked. */}
          <div className="pipe-tabs">
          {data.all.length > 1 ? (
            <div className="tabs" role="tablist" aria-label="Pipelines">
              {data.all.map((p) => (
                <button key={p.name} type="button" role="tab" className="tab" aria-selected={p.name === shown.name}
                  data-explain={p.ours ? undefined : "Your own way of working"} onClick={() => show(p.name)}>
                  {p.title}{p.in_use ? <>{" "}<Badge tone="success">In use</Badge></> : p.ours ? null : <>{" "}<Badge plain>Yours</Badge></>}
                </button>
              ))}
            </div>
          ) : null}
          <BringIn opened={show} />
          </div>
          <div className="pipe-about" role={data.all.length > 1 ? "tabpanel" : undefined} aria-label={shown.title}>
            {shown.ours ? <p className="prose">{shown.description}</p> : <OwnWords pipeline={shown} change={change} />}
            {assistants.available === null || assistants.available === undefined ? null : (
              <PipelineActions key={shown.name} pipeline={shown} inUse={inUse.title} using={choosing} use={use} opened={show}
                removed={() => { setParams({}, { replace: true }); if (!viewed) load(); }} />
            )}
            {chooseProblem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{chooseProblem}</span></p> : null}
            {data.problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{data.problem}</span></p> : null}
          </div>
        </section>
      ) : null}

      {agents && plan && shown ? (
        <>
          <div className="modes__row" role="group" aria-label="How to show them">
            <button type="button" className="mode" aria-pressed={!drawn} onClick={() => draw(false)}>As a list</button>
            <button type="button" className="mode" aria-pressed={drawn} onClick={() => draw(true)}>As a diagram, for experts</button>
          </div>
          {drawn ? <>
          {/* A canvas per pipeline: switching tabs starts the new graph at its own place and zoom. */}
          {/* The side panel opens beside the graph, in the page (a panel over the window's edge would cover
              the chat): the canvas narrows, and the boxes stay where they are. */}
          <div className={openedPlace ? "pipe-split is-open" : "pipe-split"}>
            <div className="pipe-split__graph">
              <Canvas key={shown.name}>
                <Graph pipeline={shown} models={data?.models ?? []} change={change} cols={plan.cols} arrows={plan.arrows} offAgents={agents.filter((a) => !on(a.agent)).map((a) => a.agent).join(",")}
                  assistants={assistants} places={places} opened={opened} onOpen={setOpened} placeName={placeName}
                  top={skips ? skips * LANE + 20 : 12} bottom={backs ? backs * LANE + 24 : 24} right={plan.aside ? 28 : 0} />
              </Canvas>
            </div>
            {openedPlace ? <StepsPanel place={openedPlace} title={placeName(openedPlace.at)} onClose={() => setOpened(null)} /> : null}
          </div>
          <MarksKey listed={shown.steps?.listed ?? false} />
          <HowItWorks pipeline={shown} />
          <details className="stack-s pipe-fold">
            <summary><h2 className="t-h3">Who passes what</h2></summary>
            <ul className="pipe-arrows">
              {plan.arrows.map((a) => (
                <li key={`${a.from}-${a.to}`} className={on(a.from) && on(a.to) ? "" : "is-off"}>
                  <b>{name(a.from)}</b> → <b>{name(a.to)}</b>: {a.what}
                  {!on(a.from) || !on(a.to) ? <span className="muted"> (not while {name(on(a.from) ? a.to : a.from)} is off)</span> : null}
                </li>
              ))}
            </ul>
            <p className="muted small">The arrows can't be changed here yet: they show how the app passes the work along.</p>
          </details>
          </> : (
            <div className="pipe-list">
              {agents.map((a) => <Node key={a.agent} pipeline={shown} models={data?.models ?? []} change={change} agent={a} assistants={assistants} />)}
            </div>
          )}
          <OwnSettings key={shown.name} pipeline={shown} models={data?.models ?? []} change={change} />
          <ForAllAssistants assistants={assistants} />
        </>
      ) : null}
    </div>
  );
}

/*
 * How it works (2026-11-09): what no box shows. How the pipeline plans and how it builds, each a
 * block of code with its steps in words (agents/pipelines.py's BLOCK_WORDS, settings filled in) and
 * its settings, then the code tools it turns on: code that mends or checks what an assistant wrote.
 */
function HowItWorks({ pipeline }: { pipeline: PipelineView }) {
  return (
    <section className="stack" aria-labelledby="how-h">
      <h2 className="t-h3" id="how-h">How it works</h2>
      <div className="pipe-how">
        {pipeline.organize ? <BlockCard own={!pipeline.ours} heading="Organizing" block={pipeline.organize} /> : null}
        {pipeline.analyze ? <BlockCard own={!pipeline.ours} heading="Analysing" block={pipeline.analyze} /> : null}
        <BlockCard own={!pipeline.ours} heading="Planning" block={pipeline.plan} />
        <BlockCard own={!pipeline.ours} heading="Building" block={pipeline.build} />
      </div>
      {/* In one of the person's own they are switches, below (OwnSettings). */}
      {pipeline.tools.length && pipeline.ours ? (
        <details className="stack-s pipe-fold">
          <summary><h3 className="pipe-how__h">Code between the assistants <span className="muted">({pipeline.tools.length})</span></h3></summary>
          <p className="muted small">No model: code that mends or checks what an assistant wrote, turned on by this pipeline.</p>
          <dl className="pipe-code">
            {pipeline.tools.map((tool) => (
              <div key={tool.name} className="pipe-code__row">
                <dt>{tool.title}</dt>
                <dd className="muted small">{tool.what}</dd>
              </div>
            ))}
          </dl>
        </details>
      ) : null}
    </section>
  );
}

function BlockCard({ heading, block, own }: { heading: string; block: PipelineBlock; own: boolean }) {
  return (
    <article className="card stack-s" aria-label={`${heading}: ${block.title}`}>
      <h3 className="pipe-how__h">{heading} · {block.title}</h3>
      <ol className="pipe-steps">
        {block.steps.map((step, i) => <li key={i}>{step}</li>)}
      </ol>
      {block.settings.length && !own ? (
        <details className="small">
          <summary>Its settings</summary>
          <ul className="pipe-settings">
            {block.settings.map((s) => <li key={s.name}><code>{s.name}</code>: {s.value}</li>)}
          </ul>
        </details>
      ) : null}
    </article>
  );
}

/*
 * The boxes in their columns, with the arrows drawn over them from where the boxes are in the graph
 * (measured after each render and whenever a box changes size).
 */
function Graph({ pipeline, models, change, cols, arrows, offAgents, assistants, places, opened, onOpen, placeName, top, bottom, right }: {
  pipeline: PipelineView; models: AssistantModel[]; change: ChangeIt;
  cols: AgentInstructions[][]; arrows: Arrow[]; offAgents: string; assistants: Assistants;
  places: Map<string, PipelinePlace>; opened: string | null; onOpen: (at: string) => void; placeName: (at: string) => string;
  top: number; bottom: number; right: number;
}) {
  const box = useRef<HTMLDivElement>(null);
  const nodes = useRef(new Map<string, HTMLElement>());
  const [drawn, setDrawn] = useState<{ lines: Drawn[]; words: Words[]; marks: Mark[] }>({ lines: [], words: [], marks: [] });
  // The arrows that carry a mark, as one string, so the drawing is redone only when they change.
  const marked = [...places.keys()].filter((at) => at.includes(">")).join(",");
  const lastDrawn = useRef("");

  const measure = useCallback(() => {
    const frame = box.current;
    if (!frame) return;
    // Where each box is, in the graph's own pixels: offsets, which the canvas's zoom leaves alone.
    const at = new Map<string, { l: number; r: number; t: number; b: number; cx: number; cy: number; w: number; lowest: boolean }>();
    cols.forEach((col) => col.forEach((a, i) => {
      const el = nodes.current.get(a.agent);
      if (!el) return;
      let l = 0, t = 0;
      for (let e: HTMLElement | null = el; e && e !== frame; e = e.offsetParent as HTMLElement | null) { l += e.offsetLeft; t += e.offsetTop; }
      const w = el.offsetWidth, h = el.offsetHeight;
      at.set(a.agent, { l, r: l + w, t, b: t + h, cx: l + w / 2, cy: t + h / 2, w, lowest: i === col.length - 1 });
    }));
    if (at.size === 0) return;
    const all = [...at.values()];
    // The boxes an arrow passes over or under, from one x to another: its lane keeps clear of those only.
    const passed = (x1: number, x2: number) => all.filter((n) => n.r > Math.min(x1, x2) && n.l < Math.max(x1, x2));
    const lines: Drawn[] = [], words: Words[] = [], marks: Mark[] = [];
    // An arrow's mark goes just by its words (issue #66).
    const hasMark = new Set(marked.split(","));
    const markAt = (a: Arrow, x: number, y: number) => {
      if (hasMark.has(`${a.from}>${a.to}`)) marks.push({ x, y, at: `${a.from}>${a.to}` });
    };
    const isOff = new Set(offAgents.split(","));
    const off = (a: Arrow) => isOff.has(a.from) || isOff.has(a.to);
    const names = new Map(cols.flat().map((a) => [a.agent, a.name]));
    const title = (a: Arrow) => `${names.get(a.from)} → ${names.get(a.to)}: ${a.what}`;
    const average = (v: number[]) => v.reduce((p, x) => p + x, 0) / v.length;
    const r = 8; // corner radius

    // On to the next column: from the right side of one box to the left side of the next, the words
    // just above the arrow, wrapped to the gap. Arrows from one box with the same words ("a draft
    // that passes STACK", to both students) share one label, between them.
    const said = new Map<string, { xs: number[]; ys: number[]; width: number }>();
    arrows.filter((a) => a.kind === "next").forEach((a) => {
      const s = at.get(a.from), t = at.get(a.to);
      if (!s || !t) return;
      const mid = (s.r + t.l) / 2;
      lines.push({ d: `M${s.r},${s.cy} C${mid},${s.cy} ${mid},${t.cy} ${t.l - 2},${t.cy}`, off: off(a), title: title(a) });
      markAt(a, mid, (s.cy + t.cy) / 2 + 14);
      const key = `${a.from}|${a.what}`;
      const label = said.get(key) ?? { xs: [], ys: [], width: t.l - s.r - 8 };
      label.xs.push(mid);
      label.ys.push((s.cy + t.cy) / 2);
      said.set(key, label);
    });
    said.forEach(({ xs, ys, width }, key) => {
      const one = xs.length === 1;
      words.push({ x: average(xs), y: one ? average(ys) - 6 : average(ys), text: key.split("|")[1], align: one ? "above" : "center", width });
    });

    // A lane over a stretch: the first one free of the lanes already taken there, starting just clear
    // of the boxes and moving away from them (up above the boxes, down below them).
    const overlaps = (p: [number, number], q: [number, number]) => p[0] < q[1] + 12 && q[0] < p[1] + 12;
    const lane = (taken: { span: [number, number]; y: number }[], span: [number, number], y: number, away: number) => {
      while (taken.some((o) => overlaps(o.span, span) && Math.abs(o.y - y) < LANE)) y += away;
      taken.push({ span, y });
      return y;
    };

    // Skipping a column: out of the box's top, along a lane above the boxes it passes, into the other's top.
    const over: { span: [number, number]; y: number }[] = [];
    arrows.filter((a) => a.kind === "skip").forEach((a) => {
      const s = at.get(a.from), t = at.get(a.to);
      if (!s || !t) return;
      const y = lane(over, [s.cx, t.cx], Math.min(...passed(s.cx, t.cx).map((n) => n.t)) - 24, -LANE);
      lines.push({ d: `M${s.cx},${s.t} V${y + r} Q${s.cx},${y} ${s.cx + r},${y} H${t.cx - r} Q${t.cx},${y} ${t.cx},${y + r} V${t.t - 2}`, off: off(a), title: title(a) });
      words.push({ x: (s.cx + t.cx) / 2, y, text: a.what, align: "center" });
      markAt(a, (s.cx + t.cx) / 2, y + 16);
    });

    // Back: out of the box's bottom (or, if another box is under it, out of its right side and down
    // past them), along a lane under the boxes it passes, into the other's bottom. Arrows into one
    // box come in side by side, the lowest lane's leftmost, so none crosses another.
    const back = arrows.filter((a) => a.kind === "back" && at.get(a.from) && at.get(a.to)).map((a) => {
      const s = at.get(a.from)!, t = at.get(a.to)!;
      return { a, s, t, sx: s.lowest ? s.l + s.w * 0.3 : s.r + 14, y: 0 };
    });
    const under: { span: [number, number]; y: number }[] = [];
    // Left-hand boxes first, and in a column the lower one first: an arrow going down past the boxes
    // under its own then takes a lane below theirs, so the two never cross.
    back.sort((p, q) => p.s.l - q.s.l || q.s.t - p.s.t);
    back.forEach((e) => { e.y = lane(under, [e.t.cx, e.sx], Math.max(...passed(e.t.cx, e.sx).map((n) => n.b)) + 28, LANE); });
    const into = new Map<string, typeof back>();
    back.forEach((e) => into.set(e.a.to, [...(into.get(e.a.to) ?? []), e]));
    into.forEach((list) => {
      list.sort((p, q) => q.y - p.y);
      const shown = new Set<string>();
      list.forEach((e, k) => {
        const y = e.y;
        const tx = Math.min(e.t.cx + k * 24, e.t.r - 10);
        const start = e.s.lowest ? `M${e.sx},${e.s.b} V${y - r} Q${e.sx},${y} ${e.sx - r},${y}`
          : `M${e.s.r},${e.s.cy} H${e.sx - r} Q${e.sx},${e.s.cy} ${e.sx},${e.s.cy + r} V${y - r} Q${e.sx},${y} ${e.sx - r},${y}`;
        lines.push({ d: `${start} H${tx + r} Q${tx},${y} ${tx},${y - r} V${e.t.b + 2}`, off: off(e.a), title: title(e.a) });
        if (!shown.has(e.a.what)) { shown.add(e.a.what); words.push({ x: (tx + e.sx) / 2, y, text: e.a.what, align: "center" }); }
        markAt(e.a, (tx + e.sx) / 2, y + 16);
      });
    });
    // Measured after every render: drawn again only when something moved, or it would never stop. Nothing
    // drawn may change where the boxes are: the room for the lanes comes from counting the arrows, and the
    // drawing takes the frame's size from CSS. (Room measured from the drawing fed each render's rounding
    // into the next, and the page redrew itself until React gave up: error #185, 2026-11-05.)
    const next = { lines, words, marks };
    const key = JSON.stringify(next);
    if (key !== lastDrawn.current) { lastDrawn.current = key; setDrawn(next); }
  }, [cols, arrows, offAgents, marked]);

  useLayoutEffect(measure);
  useEffect(() => {
    const watch = new ResizeObserver(() => measure());
    if (box.current) watch.observe(box.current);
    nodes.current.forEach((el) => watch.observe(el));
    return () => watch.disconnect();
  }, [measure]);

  return (
    <div className="pipe" ref={box} style={{ paddingTop: top, paddingBottom: bottom, paddingRight: 24 + right }}>
      <svg className="pipe__lines" aria-hidden="true">
        <defs>
          <marker id="pipe-head" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0,0 L10,5 L0,10 z" />
          </marker>
        </defs>
        {drawn.lines.map((l, i) => (
          <path key={i} d={l.d} className={l.off ? "pipe__line is-off" : "pipe__line"} markerEnd="url(#pipe-head)"><title>{l.title}</title></path>
        ))}
      </svg>
      {drawn.words.map((w, i) => (
        <span key={i} className={`pipe__words pipe__words--${w.align}${w.width ? " pipe__words--wrap" : ""}`}
          style={{ left: w.x, top: w.y, maxWidth: w.width }} aria-hidden="true">{w.text}</span>
      ))}
      {drawn.marks.map((m) => {
        const place = places.get(m.at);
        return place ? <PlaceMark key={m.at} place={place} title={placeName(m.at)} open={opened === m.at} onOpen={onOpen}
          style={{ left: m.x, top: m.y }} /> : null;
      })}
      {cols.map((col, i) => (
        <div key={i} className="pipe__col">
          {col.map((a) => (
            <Node key={a.agent} pipeline={pipeline} models={models} change={change} agent={a} assistants={assistants} place={places.get(a.agent)} open={opened === a.agent}
              onOpen={onOpen}
              ref={(el) => { if (el) nodes.current.set(a.agent, el); else nodes.current.delete(a.agent); }} />
          ))}
        </div>
      ))}
    </div>
  );
}

/*
 * The graph on a canvas of its own (Michele, 2026-11-05): drawn roomy, it is wider than the page, so
 * a drag moves it and Ctrl with the wheel (or a pinch) zooms where the pointer is; Zoom out, Zoom in and Show all
 * do the same from the keyboard. The canvas is as tall as the graph at its opening zoom (100%, or less
 * for a very wide graph: see the opening ref below). A graph smaller than the
 * canvas sits in its middle; a bigger one can be moved until its edge is EDGE inside the canvas.
 */
const STEPS = [0.4, 0.5, 0.6, 0.75, 0.9, 1, 1.25, 1.5];
const EDGE = 48;

function Canvas({ children }: { children: ReactNode }) {
  const view = useRef<HTMLDivElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const [at, setAt] = useState({ x: 0, y: 0, k: 1 });
  const [height, setHeight] = useState<number>();
  const [dragging, setDragging] = useState(false);
  // The place right now, ahead of the next render: wheel events come faster than renders.
  const now = useRef(at);
  const drag = useRef<{ id: number; dx: number; dy: number } | null>(null);

  /* The graph at x, y and zoom k, kept within reach. */
  const place = useCallback((x: number, y: number, k: number) => {
    const v = view.current, s = stage.current;
    if (!v || !s) return;
    const fit = (pos: number, outer: number, inner: number) =>
      inner <= outer ? (outer - inner) / 2 : Math.min(EDGE, Math.max(outer - inner - EDGE, pos));
    const next = { x: fit(x, v.clientWidth, s.offsetWidth * k), y: fit(y, v.clientHeight, s.offsetHeight * k), k };
    if (next.x === now.current.x && next.y === now.current.y && next.k === now.current.k) return;
    now.current = next;
    setAt(next);
  }, []);

  /* Zoom to k, keeping the canvas's point px, py (its middle, unless given) where it is. */
  const zoom = useCallback((k: number, px?: number, py?: number) => {
    const v = view.current;
    if (!v) return;
    const { x, y, k: was } = now.current;
    const to = Math.min(STEPS[STEPS.length - 1], Math.max(STEPS[0], k));
    const cx = px ?? v.clientWidth / 2, cy = py ?? v.clientHeight / 2;
    place(cx - (cx - x) * to / was, cy - (cy - y) * to / was, to);
  }, [place]);

  /* The next zoom step up or down from where it is now. */
  const step = (up: boolean) => {
    const k = now.current.k;
    const next = up ? STEPS.find((s) => s > k + 0.001) : [...STEPS].reverse().find((s) => s < k - 0.001);
    if (next) zoom(next);
  };
  const showAll = () => {
    const v = view.current, s = stage.current;
    if (v && s) place(0, 0, Math.min(1, v.clientWidth / s.offsetWidth, v.clientHeight / s.offsetHeight));
  };

  // The canvas as tall as the graph at its opening zoom, and the graph kept within reach when either changes
  // size. The opening zoom is 100%, but for a graph more than twice as wide as the canvas (Small steps'
  // 19 boxes, 2026-11-09: at 100% it opened on empty canvas), the step that fits its width, never below 60%.
  const opening = useRef<number | null>(null);
  useEffect(() => {
    const v = view.current, s = stage.current;
    if (!v || !s) return;
    const watch = new ResizeObserver(() => {
      if (opening.current === null && v.clientWidth > 0 && s.offsetWidth > 0) {
        const fits = v.clientWidth / s.offsetWidth;
        opening.current = fits >= 0.5 ? 1 : Math.max(0.6, [...STEPS].reverse().find((k) => k <= fits) ?? 0.6);
        place(0, 0, opening.current);
      }
      setHeight(s.offsetHeight * (opening.current ?? 1));
      place(now.current.x, now.current.y, now.current.k);
    });
    watch.observe(v);
    watch.observe(s);
    return () => watch.disconnect();
  }, [place]);

  // Ctrl and the wheel, or a pinch, zooms where the pointer is; sideways, on a touchpad, it moves the graph. The wheel alone
  // scrolls the page: it zoomed, and a tester on the way to what is below got stuck in the graph (T12, 2026-12-30).
  // Not React's onWheel, which can't stop the page scrolling too.
  useEffect(() => {
    const v = view.current;
    if (!v) return;
    const wheel = (e: WheelEvent) => {
      const sideways = Math.abs(e.deltaX) > Math.abs(e.deltaY);
      if (!sideways && !e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      const { x, y, k } = now.current;
      if (sideways) return place(x - e.deltaX, y, k);
      const r = v.getBoundingClientRect();
      zoom(k * Math.exp(-e.deltaY * (e.deltaMode === 1 ? 0.05 : 0.002)), e.clientX - r.left, e.clientY - r.top);
    };
    v.addEventListener("wheel", wheel, { passive: false });
    return () => v.removeEventListener("wheel", wheel);
  }, [place, zoom]);

  // A drag from anywhere but a link, a button or a menu moves the graph.
  const down = (e: PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0 || (e.target as Element).closest("a, button, select, input, textarea, label")) return;
    drag.current = { id: e.pointerId, dx: e.clientX - now.current.x, dy: e.clientY - now.current.y };
    e.currentTarget.setPointerCapture(e.pointerId);
    setDragging(true);
  };
  const move = (e: PointerEvent<HTMLDivElement>) => {
    const d = drag.current;
    if (d && d.id === e.pointerId) place(e.clientX - d.dx, e.clientY - d.dy, now.current.k);
  };
  const up = (e: PointerEvent<HTMLDivElement>) => {
    if (drag.current?.id !== e.pointerId) return;
    drag.current = null;
    setDragging(false);
  };

  return (
    <div className="stack-s">
      <div className="pipe-tools">
        <span className="muted small">Drag it to move, Ctrl and the wheel to zoom.</span>
        <Button size="sm" kind="quiet" icon="minus" onClick={() => step(false)}>Zoom out</Button>
        <span className="small pipe-tools__k">{Math.round(at.k * 100)}%</span>
        <Button size="sm" kind="quiet" icon="plus" onClick={() => step(true)}>Zoom in</Button>
        <Button size="sm" kind="quiet" onClick={showAll}>Show all</Button>
      </div>
      {/* The browser scrolls the canvas to show what the keyboard reached: that becomes a move, so the
          zoom and the drag stay right. */}
      <div ref={view} className={dragging ? "pipe-view is-dragging" : "pipe-view"} style={{ height }}
        role="group" aria-label="The assistants and their arrows"
        onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up}
        onScroll={(e) => {
          const v = e.currentTarget, dx = v.scrollLeft, dy = v.scrollTop;
          if (!dx && !dy) return;
          v.scrollLeft = 0;
          v.scrollTop = 0;
          place(now.current.x - dx, now.current.y - dy, now.current.k);
        }}>
        <div ref={stage} className="pipe-stage" style={{ transform: `translate(${at.x}px, ${at.y}px) scale(${at.k})` }}>
          {children}
        </div>
      </div>
    </div>
  );
}

/* One assistant's box: its name (to its instructions), its switch, what it does (or what
   happens while it is off), its model and effort, and how many of its parts are your own. */
function Node({ pipeline, models, change, agent, assistants, place, open, onOpen, ref }: {
  pipeline: PipelineView; models: AssistantModel[]; change: ChangeIt;
  agent: AgentInstructions; assistants: Assistants; place?: PipelinePlace; open?: boolean; onOpen?: (at: string) => void;
  ref?: (el: HTMLElement | null) => void;
}) {
  // In one of the person's own pipelines, the box is the pipeline's; elsewhere, what they set for everything.
  const own = !pipeline.ours, row = own ? null : assistants.row(agent.agent);
  const said = pipeline.assistants[agent.agent];
  const off = !(said?.on ?? assistants.row(agent.agent)?.enabled ?? true);
  const mine = agent.parts.filter((p) => (own ? p.whose === "pipeline" : p.changed)).length;
  const href = hrefFor("agents", {}, own ? { agent: agent.agent, pipeline: pipeline.name } : { agent: agent.agent });
  return (
    <article ref={ref} className={off ? "pipe-node is-off" : "pipe-node"} aria-label={`${agent.name}${off ? ", off" : ""}`}>
      <div className="spread">
        <Link className="pipe-node__name" to={href} title={`What ${agent.name} is told`}>{agent.name}</Link>
        {row ? <OnOff row={row} assistants={assistants} /> : null}
      </div>
      <p className="muted small pipe-node__role">{off ? <>Off: {agent.off_means}</> : agent.role}</p>
      {own ? <OwnPicks agent={agent.agent} name={agent.name} canSwitchOff={!!agent.can_switch_off} pipeline={pipeline} models={models}
        assistants={assistants} change={change} /> : <TheirPicks agent={agent.agent} pipeline={pipeline} models={models} />}
      {row ? (
        <div className="pipe-node__picks">
          <ModelPick row={row} assistants={assistants} />
          <EffortPick row={row} assistants={assistants} />
        </div>
      ) : null}
      {row ? <DefaultChip changed={offRecommended(row)} label="Your choice"
        onReset={() => assistants.change(row.agent, { model: row.recommended.model, effort: row.recommended.effort })} /> : null}
      <div className="spread">
        <Link className="small" to={href} aria-label={`Instructions for the ${agent.name}${mine ? `, ${mine} of them ${own ? "this pipeline's" : "yours"}` : ""}`}>
          Instructions{mine ? ` · ${mine} ${own ? "its own" : "yours"}` : ""}</Link>
        {place && onOpen ? <PlaceMark place={place} title={agent.name} open={!!open} onOpen={onOpen} inBox /> : null}
      </div>
    </article>
  );
}

/*
 * A place's mark (issue #66): the number of code steps there, and a person where you come in, in the
 * waiting colour when the run waits for you there. It opens the side panel; drawn on an arrow by its
 * words, or in a box.
 */
function PlaceMark({ place, title, open, onOpen, style, inBox }: {
  place: PipelinePlace; title: string; open: boolean; onOpen: (at: string) => void; style?: CSSProperties; inBox?: boolean;
}) {
  const waits = place.moments.some((m) => m.state === "waits");
  const said = [place.steps ? `${place.steps} code step${place.steps === 1 ? "" : "s"}` : "",
    place.moments.length ? (waits ? "the run waits for you" : "you can step in") : ""].filter(Boolean).join(", ");
  return (
    <button type="button" className={`pipe-mark${inBox ? "" : " pipe-mark--arrow"}${open ? " is-open" : ""}`} style={style}
      aria-expanded={open} aria-label={`${title}: ${said}. Show what happens there`} title={`${title}: ${said}`}
      onClick={() => onOpen(place.at)}>
      {place.steps ? <span className="pipe-mark__part"><Icon name="code" />{place.steps}</span> : null}
      {place.moments.length ? (
        <span className={`pipe-mark__part pipe-mark__you${waits ? " is-waits" : ""}`}><Icon name="user" /></span>
      ) : null}
    </button>
  );
}

/* What the marks mean, under the graph; and, for a pipeline whose code isn't listed yet, that it isn't. */
function MarksKey({ listed }: { listed: boolean }) {
  return (
    <p className="muted small pipe-key">
      <span className="pipe-mark pipe-mark--key" aria-hidden="true"><span className="pipe-mark__part"><Icon name="code" />3</span></span>
      {" "}code that runs there, with no model ·{" "}
      <span className="pipe-mark pipe-mark--key" aria-hidden="true"><span className="pipe-mark__part pipe-mark__you is-waits"><Icon name="user" /></span></span>
      {" "}the run waits for you there ·{" "}
      <span className="pipe-mark pipe-mark--key" aria-hidden="true"><span className="pipe-mark__part pipe-mark__you"><Icon name="user" /></span></span>
      {" "}you can step in. A mark opens what happens there.
      {listed ? null : <> This pipeline's code isn't listed yet: How it works, below, says it in words.</>}
    </p>
  );
}

/*
 * The side panel of one box or arrow (issue #66): where you come in first, then the code, group by group,
 * in the order it runs, each step with its kind and where its code is. Escape or Close shuts it, and the
 * mark that opened it gets the focus back.
 */
function StepsPanel({ place, title, onClose }: { place: PipelinePlace; title: string; onClose: () => void }) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    heading.current?.focus();
    return () => { if (opener && opener.isConnected) opener.focus(); };
  }, [place.at]);
  return (
    <aside className="pipe-panel" aria-labelledby="pipe-panel-h"
      onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); onClose(); } }}>
      <div className="pipe-panel__head">
        <h2 className="t-h3" id="pipe-panel-h" tabIndex={-1} ref={heading}>{title}</h2>
        <IconButton icon="x" label="Close" onClick={onClose} />
      </div>
      <div className="pipe-panel__body stack">
        {place.moments.length ? (
          <section className="stack-s" aria-label="Where you come in">
            <h3 className="pipe-how__h">Where you come in</h3>
            <ul className="pipe-panel__list">
              {place.moments.map((m) => (
                <li key={m.name} className={`pipe-moment${m.state === "waits" ? " is-waits" : ""}`}>
                  <div className="row-s">
                    <b>{m.title}</b>
                    <Badge tone={m.state === "waits" ? "warning" : ""}>{m.state === "waits" ? "Waits for you" : "You can step in"}</Badge>
                  </div>
                  <p className="small">{m.what}</p>
                  {m.buttons.length ? <p className="muted small">On the page: {m.buttons.map((b) => verbLabel(b)).join(" · ")}</p> : null}
                </li>
              ))}
            </ul>
          </section>
        ) : null}
        {place.groups.map((g, i) => (
          <section key={`${g.group}-${i}`} className="stack-s" aria-label={g.title}>
            <h3 className="pipe-how__h">{g.title}</h3>
            <ol className="pipe-panel__list">
              {g.steps.map((step) => (
                <li key={step.name} className={`pipe-step${step.on ? "" : " is-off"}`}>
                  <div className="row-s">
                    <b>{step.title}</b>
                    <span className={`pipe-kind pipe-kind--${step.kind}`}>{step.kind_words.split(":")[0]}</span>
                    {step.switched_off ? <Badge tone="warning">Switched off by this pipeline</Badge>
                      : step.on ? null : <Badge>Off in this pipeline</Badge>}
                  </div>
                  <p className="small">{step.what}{step.when ? <span className="muted"> Only {step.when}.</span> : null}</p>
                  <p className="muted small"><code>{step.module.split(".").join("/")}.py</code> · <code>{step.function}</code>
                    {step.every_build ? <> · every pipeline's builds run it</> : null}
                    {step.can_switch_off ? <> · a house rule: a pipeline can switch it off</> : null}</p>
                  {step.lists.map((list) => <CheckListBox key={list.name} list={list} />)}
                  {step.code ? <StepCodeBox step={step.name} /> : null}
                </li>
              ))}
            </ol>
          </section>
        ))}
        {place.steps ? <p className="muted small">The code can't be changed here yet: that is the next part of issue #66.</p> : null}
      </div>
    </aside>
  );
}
