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
 * Layout: an arrow to an agent later in the pipeline's order goes down, to the next row, or round
 * the left when it skips a row; one to an earlier agent goes back up round the right. Each box
 * is put in the row below everything that hands work down to it.
 */
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { api, ApiError, type AgentInstructions, type PipelineInUse } from "../api";
import { DefaultChip } from "../components/DefaultChip";
import { BackLink, Button, ErrorCard, Icon, SkeletonRows } from "../components/ui";
import { useChat, useScreen } from "../chat/useChat";
import { hrefFor } from "../shell/pages";
import { EffortPick, ForAllAssistants, ModelPick, OnOff, offRecommended, useAssistants, type Assistants } from "../settings/assistants";

type Arrow = { from: string; to: string; what: string; kind: "down" | "skip" | "back" };

/* Each agent's row, and each arrow's kind: the agents come in pipeline order (the registry's). */
function layOut(agents: AgentInstructions[]) {
  const index = new Map(agents.map((a, i) => [a.agent, i]));
  const row = new Map<string, number>(agents.map((a) => [a.agent, 0]));
  agents.forEach((a) => a.hands_to.forEach(({ to }) => {
    if ((index.get(to) ?? -1) > index.get(a.agent)!) row.set(to, Math.max(row.get(to)!, row.get(a.agent)! + 1));
  }));
  const arrows: Arrow[] = agents.flatMap((a) => a.hands_to.map(({ to, what }) => {
    const down = (index.get(to) ?? -1) > index.get(a.agent)!;
    const kind: Arrow["kind"] = !down ? "back" : row.get(to)! - row.get(a.agent)! > 1 ? "skip" : "down";
    return { from: a.agent, to, what, kind };
  }));
  const rows: AgentInstructions[][] = [];
  agents.forEach((a) => { (rows[row.get(a.agent)!] ??= []).push(a); });
  return { rows: rows.filter(Boolean), arrows };
}

// Room beside the boxes for the arrows that go round: a lane each, and the skip arrows' words.
const LANE = 18, SKIP_WORDS = 96;

type Drawn = { d: string; off: boolean; title: string };
type Words = { x: number; y: number; text: string; align: "center" | "right" };

/* The pipeline's own assistants, in its order, each with the arrows the pipeline has from it. */
function inPipeline(agents: AgentInstructions[], pipeline: PipelineInUse): AgentInstructions[] {
  return pipeline.agents.flatMap((name) => {
    const agent = agents.find((a) => a.agent === name);
    if (!agent) return [];
    return [{ ...agent, hands_to: pipeline.arrows.filter((a) => a.from === name).map(({ to, what }) => ({ to, what })) }];
  });
}

export function PipelinePage() {
  const [agents, setAgents] = useState<AgentInstructions[] | null>(null);
  const [pipeline, setPipeline] = useState<PipelineInUse | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);
  const assistants = useAssistants();
  const load = useCallback(() => {
    api.agents().then((r) => {
      setFailure(null);
      setPipeline(r.pipeline);
      setAgents(inPipeline(r.agents, r.pipeline));
    }, (e: ApiError) => setFailure(e));
  }, []);
  useEffect(load, [load]);
  // A part changed from the chat changes a box's "yours" count.
  const chat = useChat();
  const changedFromChat = chat.sitting?.events.filter((e) => e.event === "instructions_changed").length ?? 0;
  useEffect(() => { if (changedFromChat) load(); }, [changedFromChat, load]);
  useScreen({ page: "pipeline" });
  useEffect(() => { document.title = "Assistants · STACK authoring"; }, []);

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
          <p className="muted prose">The assistants, and how each one passes the work on.
            {assistants.available ? <> Switch one on or off, or change its model or thinking effort, right in its box: this is
              the one place to change them, and new conversations use them.</> : null}
            {" "}A name opens what that assistant is told.
            {assistants.available === false ? <> Their models and thinking efforts are set by this server's .env file.</> : null}</p>
          {/* Ours says nothing more: the page reads as it always has. */}
          {pipeline && pipeline.name !== "standard" ? (
            <p className="muted prose">The pipeline in use: <b>{pipeline.title}</b>. {pipeline.description}</p>
          ) : null}
          {pipeline?.problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{pipeline.problem} These are ours.</span></p> : null}
        </div>
      </div>

      {failure ? <ErrorCard title="We couldn't read the assistants." safe={<>{failure.detail}</>}
        actions={<Button size="sm" onClick={() => { setFailure(null); load(); }}>Try again</Button>} /> : null}
      {!agents && !failure ? <SkeletonRows n={5} /> : null}
      {assistants.problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{assistants.problem}</span></p> : null}

      {agents && plan ? (
        <>
          <Graph rows={plan.rows} arrows={plan.arrows} offAgents={agents.filter((a) => !on(a.agent)).map((a) => a.agent).join(",")}
            assistants={assistants}
            left={skips ? SKIP_WORDS + skips * LANE + 24 : 24} right={backs * LANE + 32} />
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
            <p className="muted small">The arrows can't be changed yet: they show how the app passes the work along today.
              Changing them here is still to come (the editable pipeline).</p>
          </section>
          <ForAllAssistants assistants={assistants} />
        </>
      ) : null}
    </div>
  );
}

/*
 * The boxes in their rows, with the arrows drawn over them from where the boxes are on screen
 * (measured after each render and whenever a box changes size).
 */
function Graph({ rows, arrows, offAgents, assistants, left, right }: {
  rows: AgentInstructions[][]; arrows: Arrow[]; offAgents: string; assistants: Assistants; left: number; right: number;
}) {
  const box = useRef<HTMLDivElement>(null);
  const nodes = useRef(new Map<string, HTMLElement>());
  const [drawn, setDrawn] = useState<{ lines: Drawn[]; words: Words[]; w: number; h: number }>({ lines: [], words: [], w: 0, h: 0 });
  const lastDrawn = useRef("");

  const measure = useCallback(() => {
    const frame = box.current;
    if (!frame) return;
    const origin = frame.getBoundingClientRect();
    const at = new Map<string, { l: number; r: number; t: number; b: number; cx: number; h: number; rightmost: boolean }>();
    rows.forEach((row) => row.forEach((a, i) => {
      const el = nodes.current.get(a.agent);
      if (!el) return;
      const r = el.getBoundingClientRect();
      const l = r.left - origin.left, t = r.top - origin.top;
      at.set(a.agent, { l, r: l + r.width, t, b: t + r.height, cx: l + r.width / 2, h: r.height, rightmost: i === row.length - 1 });
    }));
    if (at.size === 0) return;
    const all = [...at.values()];
    const leftmost = Math.min(...all.map((n) => n.l)), rightmost = Math.max(...all.map((n) => n.r));
    const lines: Drawn[] = [], words: Words[] = [];
    const isOff = new Set(offAgents.split(","));
    const off = (a: Arrow) => isOff.has(a.from) || isOff.has(a.to);
    const names = new Map(rows.flat().map((a) => [a.agent, a.name]));
    const title = (a: Arrow) => `${names.get(a.from)} → ${names.get(a.to)}: ${a.what}`;
    const r = 8; // corner radius

    // Down a row: from the bottom of one box to the top of the next. Arrows from one box with the
    // same words ("a draft that passes STACK", to both students) share one label.
    const said = new Map<string, { xs: number[]; y: number }>();
    arrows.filter((a) => a.kind === "down").forEach((a) => {
      const s = at.get(a.from), t = at.get(a.to);
      if (!s || !t) return;
      const mid = (s.b + t.t) / 2;
      lines.push({ d: `M${s.cx},${s.b} C${s.cx},${mid} ${t.cx},${mid} ${t.cx},${t.t - 2}`, off: off(a), title: title(a) });
      const key = `${a.from}|${a.what}`;
      const label = said.get(key) ?? { xs: [], y: mid };
      label.xs.push((s.cx + t.cx) / 2);
      said.set(key, label);
    });
    said.forEach(({ xs, y }, key) => words.push({ x: xs.reduce((p, x) => p + x, 0) / xs.length, y, text: key.split("|")[1], align: "center" }));

    // Skipping a row: out of the box's left side, down a lane on the left, into the other's left side.
    arrows.filter((a) => a.kind === "skip").forEach((a, i) => {
      const s = at.get(a.from), t = at.get(a.to);
      if (!s || !t) return;
      const x = leftmost - 24 - i * LANE, sy = s.t + s.h / 2, ty = t.t + t.h / 2;
      lines.push({ d: `M${s.l},${sy} H${x + r} Q${x},${sy} ${x},${sy + r} V${ty - r} Q${x},${ty} ${x + r},${ty} H${t.l - 2}`, off: off(a), title: title(a) });
      words.push({ x, y: (sy + ty) / 2, text: a.what, align: "center" });
    });

    // Back up: out of the box's right side (from under it, if another box is on its right), up a
    // lane on the right, into the other's right side. Each takes the innermost lane free over its
    // height; arrows into one box come in one under the other, the outer lane's highest.
    const back = arrows.filter((a) => a.kind === "back" && at.get(a.from) && at.get(a.to)).map((a) => {
      const s = at.get(a.from)!, t = at.get(a.to)!;
      return { a, s, t, sy: s.rightmost ? s.t + s.h * 0.3 : s.b + 14, lane: 0 };
    });
    const taken: [number, number][][] = [];
    // Higher boxes first, and in a row the right-hand one first: a box's arrow leaving from under it
    // then takes a lane outside its neighbour's, so the two never cross.
    back.sort((p, q) => p.s.t - q.s.t || q.s.l - p.s.l);
    back.forEach((e) => {
      const span: [number, number] = [e.t.t + e.t.h / 2, e.sy];
      let lane = 0;
      while ((taken[lane] ?? []).some(([lo, hi]) => span[0] < hi + 12 && lo < span[1] + 12)) lane++;
      (taken[lane] ??= []).push(span);
      e.lane = lane;
    });
    const into = new Map<string, typeof back>();
    back.forEach((e) => into.set(e.a.to, [...(into.get(e.a.to) ?? []), e]));
    const firstLane = rightmost + 28;
    into.forEach((list) => {
      list.sort((p, q) => q.lane - p.lane);
      const shown = new Set<string>();
      list.forEach((e, k) => {
        const x = firstLane + e.lane * LANE;
        const ty = Math.min(e.t.t + e.t.h * 0.5 + k * 30, e.t.b - 10);
        const start = e.s.rightmost ? `M${e.s.r},${e.sy} H${x - r} Q${x},${e.sy} ${x},${e.sy - r}`
          : `M${e.s.cx},${e.s.b} V${e.sy - r} Q${e.s.cx},${e.sy} ${e.s.cx + r},${e.sy} H${x - r} Q${x},${e.sy} ${x},${e.sy - r}`;
        lines.push({ d: `${start} V${ty + r} Q${x},${ty} ${x - r},${ty} H${e.t.r + 2}`, off: off(e.a), title: title(e.a) });
        if (!shown.has(e.a.what)) { shown.add(e.a.what); words.push({ x: firstLane - 8, y: ty - 10, text: e.a.what, align: "right" }); }
      });
    });
    // Measured after every render: drawn again only when something moved, or it would never stop.
    const next = { lines, words, w: frame.scrollWidth, h: frame.scrollHeight };
    const key = JSON.stringify(next);
    if (key !== lastDrawn.current) { lastDrawn.current = key; setDrawn(next); }
  }, [rows, arrows, offAgents]);

  useLayoutEffect(measure);
  useEffect(() => {
    const watch = new ResizeObserver(() => measure());
    if (box.current) watch.observe(box.current);
    nodes.current.forEach((el) => watch.observe(el));
    return () => watch.disconnect();
  }, [measure]);

  return (
    <div className="pipe-scroll">
      <div className="pipe" ref={box} style={{ paddingLeft: left, paddingRight: right }}>
        <svg className="pipe__lines" width={drawn.w} height={drawn.h} aria-hidden="true">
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
          <span key={i} className={`pipe__words pipe__words--${w.align}`} style={{ left: w.x, top: w.y }} aria-hidden="true">{w.text}</span>
        ))}
        {rows.map((row, i) => (
          <div key={i} className="pipe__row">
            {row.map((a) => (
              <Node key={a.agent} agent={a} assistants={assistants}
                ref={(el) => { if (el) nodes.current.set(a.agent, el); else nodes.current.delete(a.agent); }} />
            ))}
          </div>
        ))}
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
