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
 */
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type PointerEvent, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { api, ApiError, settingsApi, type AgentInstructions, type PipelineBlock, type PipelineInUse, type PipelineView } from "../api";
import { DefaultChip } from "../components/DefaultChip";
import { BackLink, Badge, Button, ErrorCard, Icon, SkeletonRows } from "../components/ui";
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

type Loaded = { agents: AgentInstructions[]; inUse: PipelineInUse; all: PipelineView[]; problem: string };

export function PipelinePage() {
  const [params, setParams] = useSearchParams();
  const [data, setData] = useState<Loaded | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [choosing, setChoosing] = useState(false);
  const [chooseProblem, setChooseProblem] = useState("");
  const assistants = useAssistants();
  const load = useCallback(() => {
    api.agents().then((r) => {
      setFailure(null);
      setData({ agents: r.agents, inUse: r.pipeline, all: r.pipelines ?? [], problem: r.pipelines_problem ?? "" });
    }, (e: ApiError) => setFailure(e));
  }, []);
  useEffect(load, [load]);
  // A part changed from the chat changes a box's "yours" count.
  const chat = useChat();
  const changedFromChat = chat.sitting?.events.filter((e) => e.event === "instructions_changed").length ?? 0;
  useEffect(() => { if (changedFromChat) load(); }, [changedFromChat, load]);
  useScreen({ page: "pipeline" });
  useEffect(() => { document.title = `Assistants · ${APP_NAME}`; }, []);

  // The pipeline shown: the one ?view= names (a link to it), else the one in use.
  const inUse = data?.inUse ?? null;
  const shown: PipelineView | null = data ? (data.all.find((p) => p.name === params.get("view")) ?? data.inUse) : null;
  const agents = data && shown ? inPipeline(data.agents, shown) : null;
  const show = (name: string) => {
    setChooseProblem("");
    setParams(name === inUse?.name ? {} : { view: name }, { replace: true });
  };
  // Use this one: new questions plan and build with it (the desktop app keeps it in settings.env).
  const use = (name: string) => {
    setChoosing(true);
    setChooseProblem("");
    settingsApi.setPipeline(name).then(() => {
      setChoosing(false);
      setParams({}, { replace: true });
      load();
    }, (e: ApiError) => { setChoosing(false); setChooseProblem(e.detail); });
  };

  const on = (agent: string) => assistants.row(agent)?.enabled ?? true;
  const name = (agent: string) => agents?.find((a) => a.agent === agent)?.name ?? agent;
  const plan = agents ? layOut(agents) : null;
  const skips = plan?.arrows.filter((a) => a.kind === "skip").length ?? 0;
  const backs = plan?.arrows.filter((a) => a.kind === "back").length ?? 0;

  return (
    <div className="page stack-l">
      <BackLink to="/" label="Questions" />
      <div className="page-head">
        <div className="page-head__title">
          <h1 className="t-h1">Assistants</h1>
          {/* The boxes have their switch, model and effort only in the desktop app (the walk round of 2026-10-30:
              on the web the intro promised controls no box showed). */}
          <p className="muted prose">The assistants, how each one passes the work on, and the code between them.
            {assistants.available ? <> Switch one on or off, or change its model or thinking effort, right in its box: this is
              the one place to change them, and new conversations use them.</> : null}
            {" "}A name opens what that assistant is told.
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
          {data.all.length > 1 ? (
            <div className="tabs" role="tablist" aria-label="Pipelines">
              {data.all.map((p) => (
                <button key={p.name} type="button" role="tab" className="tab" aria-selected={p.name === shown.name}
                  onClick={() => show(p.name)}>
                  {p.title}{p.in_use ? <Badge tone="success">In use</Badge> : null}
                </button>
              ))}
            </div>
          ) : null}
          <div className="pipe-about" role={data.all.length > 1 ? "tabpanel" : undefined} aria-label={shown.title}>
            <p className="prose">{shown.description}</p>
            {shown.in_use ? (
              <p className="muted small">In use: questions you start from now on are planned and built with it.</p>
            ) : (
              <div className="row-s">
                {assistants.available ? (
                  <Button size="sm" kind="primary" loading={choosing} loadingLabel="Saving…" onClick={() => use(shown.name)}>
                    Use this one</Button>
                ) : null}
                <span className="muted small">{assistants.available
                  ? <>Not in use: new questions use {inUse.title}.</>
                  : <>Not in use: this server uses {inUse.title}, which PIPELINE in its .env file chooses.</>}</span>
              </div>
            )}
            {chooseProblem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{chooseProblem}</span></p> : null}
            {data.problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{data.problem}</span></p> : null}
          </div>
        </section>
      ) : null}

      {agents && plan && shown ? (
        <>
          {/* A canvas per pipeline: switching tabs starts the new graph at its own place and zoom. */}
          <Canvas key={shown.name}>
            <Graph cols={plan.cols} arrows={plan.arrows} offAgents={agents.filter((a) => !on(a.agent)).map((a) => a.agent).join(",")}
              assistants={assistants}
              top={skips ? skips * LANE + 20 : 12} bottom={backs ? backs * LANE + 24 : 24} right={plan.aside ? 28 : 0} />
          </Canvas>
          <HowItWorks pipeline={shown} />
          <section className="stack-s" aria-labelledby="arrows-h">
            <h2 className="t-h3" id="arrows-h">Who passes what</h2>
            <ul className="pipe-arrows">
              {plan.arrows.map((a) => (
                <li key={`${a.from}-${a.to}`} className={on(a.from) && on(a.to) ? "" : "is-off"}>
                  <b>{name(a.from)}</b> → <b>{name(a.to)}</b>: {a.what}
                  {!on(a.from) || !on(a.to) ? <span className="muted"> (not while {name(on(a.from) ? a.to : a.from)} is off)</span> : null}
                </li>
              ))}
            </ul>
            <p className="muted small">The arrows can't be changed here yet: they show how the app passes the work along today.
              A pipeline's own file (definitions/pipelines/) adds or leaves out arrows; changing them here is still to come
              (the editable pipeline).</p>
          </section>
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
        <BlockCard heading="Planning" block={pipeline.plan} />
        <BlockCard heading="Building" block={pipeline.build} />
      </div>
      {pipeline.tools.length ? (
        <div className="stack-s">
          <h3 className="pipe-how__h">Code between the assistants</h3>
          <p className="muted small">No model: code that mends or checks what an assistant wrote, turned on by this pipeline.</p>
          <dl className="pipe-code">
            {pipeline.tools.map((tool) => (
              <div key={tool.name} className="pipe-code__row">
                <dt>{tool.title}</dt>
                <dd className="muted small">{tool.what}</dd>
              </div>
            ))}
          </dl>
        </div>
      ) : null}
    </section>
  );
}

function BlockCard({ heading, block }: { heading: string; block: PipelineBlock }) {
  return (
    <article className="card stack-s" aria-label={`${heading}: ${block.title}`}>
      <h3 className="pipe-how__h">{heading} · {block.title}</h3>
      <ol className="pipe-steps">
        {block.steps.map((step, i) => <li key={i}>{step}</li>)}
      </ol>
      {block.settings.length ? (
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
function Graph({ cols, arrows, offAgents, assistants, top, bottom, right }: {
  cols: AgentInstructions[][]; arrows: Arrow[]; offAgents: string; assistants: Assistants; top: number; bottom: number; right: number;
}) {
  const box = useRef<HTMLDivElement>(null);
  const nodes = useRef(new Map<string, HTMLElement>());
  const [drawn, setDrawn] = useState<{ lines: Drawn[]; words: Words[] }>({ lines: [], words: [] });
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
    const lines: Drawn[] = [], words: Words[] = [];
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
      });
    });
    // Measured after every render: drawn again only when something moved, or it would never stop. Nothing
    // drawn may change where the boxes are: the room for the lanes comes from counting the arrows, and the
    // drawing takes the frame's size from CSS. (Room measured from the drawing fed each render's rounding
    // into the next, and the page redrew itself until React gave up: error #185, 2026-11-05.)
    const next = { lines, words };
    const key = JSON.stringify(next);
    if (key !== lastDrawn.current) { lastDrawn.current = key; setDrawn(next); }
  }, [cols, arrows, offAgents]);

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
      {cols.map((col, i) => (
        <div key={i} className="pipe__col">
          {col.map((a) => (
            <Node key={a.agent} agent={a} assistants={assistants}
              ref={(el) => { if (el) nodes.current.set(a.agent, el); else nodes.current.delete(a.agent); }} />
          ))}
        </div>
      ))}
    </div>
  );
}

/*
 * The graph on a canvas of its own (Michele, 2026-11-05): drawn roomy, it is wider than the page, so
 * the wheel zooms in and out where the pointer is and a drag moves it; Zoom out, Zoom in and Show all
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

  // The wheel up and down zooms where the pointer is; sideways, on a touchpad, it moves the graph.
  // Not React's onWheel, which can't stop the page scrolling too.
  useEffect(() => {
    const v = view.current;
    if (!v) return;
    const wheel = (e: WheelEvent) => {
      e.preventDefault();
      const { x, y, k } = now.current;
      if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) return place(x - e.deltaX, y, k);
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
        <span className="muted small">Scroll the wheel over it to zoom, drag it to move.</span>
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
function Node({ agent, assistants, ref }: { agent: AgentInstructions; assistants: Assistants; ref: (el: HTMLElement | null) => void }) {
  const row = assistants.row(agent.agent);
  const off = row ? !row.enabled : false;
  const mine = agent.parts.filter((p) => p.changed).length;
  const href = hrefFor("agents", {}, { agent: agent.agent });
  return (
    <article ref={ref} className={off ? "pipe-node is-off" : "pipe-node"} aria-label={`${agent.name}${off ? ", off" : ""}`}>
      <div className="spread">
        <Link className="pipe-node__name" to={href} title={`What ${agent.name} is told`}>{agent.name}</Link>
        {row ? <OnOff row={row} assistants={assistants} /> : null}
      </div>
      <p className="muted small pipe-node__role">{off ? <>Off: {agent.off_means}</> : agent.role}</p>
      {row ? (
        <div className="pipe-node__picks">
          <ModelPick row={row} assistants={assistants} />
          <EffortPick row={row} assistants={assistants} />
        </div>
      ) : null}
      {row ? <DefaultChip changed={offRecommended(row)} label="Your choice"
        onReset={() => assistants.change(row.agent, { model: row.recommended.model, effort: row.recommended.effort })} /> : null}
      <Link className="small" to={href} aria-label={`Instructions for the ${agent.name}${mine ? `, ${mine} of them yours` : ""}`}>
        Instructions{mine ? ` · ${mine} yours` : ""}</Link>
    </article>
  );
}
