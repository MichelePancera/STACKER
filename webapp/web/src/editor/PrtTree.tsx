/*
 * The response tree as a drawing (mockup components.js, C.prtTree), from the tree data the
 * server works out with the agents' own parser (agents/prt_form.py's tree_data): only the
 * geometry is done here.
 *
 * Nodes down a column in list order, each captioned with its description, or its answer
 * test when it has none (a different typeface, not only a different colour). A branch to
 * the very next node is the straight line down, its score change beside it; a branch to
 * any other node runs in a lane left of the column into that node's circle, with an arrow;
 * a branch that stops ends in a box with its score. True edges solid green with "T", false
 * edges dashed red with "F": never colour alone. A node nothing leads to is hatched.
 *
 * Screen readers get the whole tree as one sentence per node (the svg's label); the node
 * table beside it is the way to open a node from the keyboard.
 */
import { useId } from "react";
import type { TreeNode } from "../api";

const R = 14;
const LANE = 10;

/* Words wrapped to lines of at most `width` characters. */
function wrap(text: string, width: number): string[] {
  const lines: string[] = [];
  let line = "";
  for (const word of text.split(/\s+/).filter(Boolean)) {
    if (line && (line + " " + word).length > width) { lines.push(line); line = word; }
    else line = line ? `${line} ${word}` : word;
  }
  if (line) lines.push(line);
  return lines.length ? lines : [""];
}

export function PrtTree({ nodes, open, onOpen }: { nodes: TreeNode[]; open: number; onOpen: (position: number) => void }) {
  const hatch = `hatch${useId().replace(/:/g, "")}`;
  const goes = (x: number | null) => x !== null && x >= 0 && x < nodes.length;
  const branchWords = (n: TreeNode, b: "T" | "F") => {
    const { next, change } = n.branches[b];
    return goes(next) ? `${change ? `score ${change}, then ` : ""}go to node ${nodes[next!].number}` : `score ${change}, stop`;
  };
  // Each node's spine (the branch to the very next node), and every other branch that goes on (a jump).
  const spineOf = nodes.map((n, i) => (i + 1 >= nodes.length ? "" : n.branches.F.next === i + 1 ? "F" : n.branches.T.next === i + 1 ? "T" : ""));
  const jumps: { from: number; to: number; b: "T" | "F"; lane: number }[] = [];
  nodes.forEach((n, i) => (["T", "F"] as const).forEach((b) => {
    const next = n.branches[b].next;
    if (goes(next) && b !== spineOf[i]) jumps.push({ from: i, to: next!, b, lane: 0 });
  }));
  // The shorter jumps run in the lanes nearest the column, so lines cross as little as possible.
  [...jumps].sort((a, b) => Math.abs(a.to - a.from) - Math.abs(b.to - b.from)).forEach((j, k) => { j.lane = k; });
  const X = 22 + (jumps.length ? jumps.length * LANE + 8 : 0);
  const W = X + 250;

  let top = 4;
  const cys: number[] = [];
  const rows: React.ReactNode[] = [];
  const edges: React.ReactNode[] = [];
  nodes.forEach((n, i) => {
    const cy = top + 16;
    cys.push(cy);
    const lines = wrap(n.caption, 28);
    const lastBase = cy + 5 + (lines.length - 1) * 16;
    rows.push(
      <g key={`n${i}`} className={["n", i === open && "is-open", n.unreachable && "is-unreached"].filter(Boolean).join(" ")}
        onClick={() => onOpen(i)}>
        <circle cx={X} cy={cy} r={R} style={n.unreachable ? { fill: `url(#${hatch})` } : undefined} />
        <text className="num" x={X} y={cy + 5} textAnchor="middle">{n.number}</text>
        {lines.map((l, k) => <text key={k} className={n.described ? "cap" : "cap cap--test"} x={X + 26} y={cy + 5 + k * 16}>{l}</text>)}
      </g>,
    );
    // Branch rows under the caption (a little lower under a two-line caption, so the letter clears it).
    let ys = Math.max(cy + R, lastBase + 4) + 18;
    let lastBranch = cy + R - 4;
    (["T", "F"] as const).forEach((b) => {
      if (b === spineOf[i]) return;
      const cls = b === "T" ? "e-true" : "e-false";
      const { next, change } = n.branches[b];
      edges.push(<path key={`s${i}${b}`} className={cls} d={`M${X + 10} ${cy + 10} Q${X + 12} ${ys} ${X + 26} ${ys} H${X + 62}`} />);
      edges.push(<text key={`l${i}${b}`} className={`lbl lbl-${b.toLowerCase()}`} x={X + 36} y={ys - 5}>{b}</text>);
      if (goes(next)) {
        const words = `${change ? `${change} ` : ""}→ node ${nodes[next!].number}`;
        const w = 16 + words.length * 7;
        edges.push(<g key={`j${i}${b}`} className="jump"><rect x={X + 64} y={ys - 11} width={w} height={22} rx={4} />
          <text className="score" x={X + 64 + w / 2} y={ys + 4} textAnchor="middle">{words}</text></g>);
      } else {
        edges.push(<g key={`t${i}${b}`} className="stop"><rect x={X + 64} y={ys - 11} width={56} height={22} rx={4} />
          <text className="score" x={X + 92} y={ys + 4} textAnchor="middle">{change}</text></g>);
      }
      lastBranch = ys;
      ys += 24;
    });
    top = lastBranch + 11 + 12;
  });
  // Spines: straight down from one circle to the next, the change beside it.
  nodes.forEach((n, i) => {
    const b = spineOf[i];
    if (!b) return;
    const c = n.branches[b].change;
    edges.push(<path key={`sp${i}`} className={b === "T" ? "e-true" : "e-false"} d={`M${X} ${cys[i] + R} V${cys[i + 1] - R}`} />);
    edges.push(<text key={`spl${i}`} className={`lbl lbl-${b.toLowerCase()}`} x={X + 6} y={cys[i + 1] - R - 8}>{b}{c ? ` ${c}` : ""}</text>);
  });
  // Jumps: out to the lane, along it, and into the target's circle with an arrow.
  jumps.forEach((j, k) => {
    const laneX = X - R - 6 - j.lane * LANE;
    const fromY = cys[j.from], toY = cys[j.to];
    const turn = toY > fromY ? 8 : -8;
    edges.push(<path key={`jp${k}`} className={j.b === "T" ? "e-true" : "e-false"}
      d={`M${X - R} ${fromY} H${laneX + 8} Q${laneX} ${fromY} ${laneX} ${fromY + turn} V${toY - turn} Q${laneX} ${toY} ${laneX + 8} ${toY} H${X - R - 7}`} />);
    edges.push(<path key={`ja${k}`} className={j.b === "T" ? "a-true" : "a-false"} d={`M${X - R - 7} ${toY - 4} L${X - R} ${toY} L${X - R - 7} ${toY + 4} Z`} />);
  });
  const H = top - 12 + 6;
  const summary = nodes.map((n) => {
    const what = n.described ? `Node ${n.number}, “${n.caption}”` : `Node ${n.number}, no description, tests ${n.caption}`;
    return `${what}: if true, ${branchWords(n, "T")}; if false, ${branchWords(n, "F")}.${n.unreachable ? ` Nothing leads to node ${n.number}.` : ""}`;
  }).join(" ");
  return (
    <svg className="prt-tree" width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img"
      aria-label={`The tree: ${nodes.length} ${nodes.length === 1 ? "node" : "nodes"}. ${summary}`}>
      {nodes.some((n) => n.unreachable) ? (
        <defs><pattern id={hatch} patternUnits="userSpaceOnUse" width={6} height={6} patternTransform="rotate(45)">
          <rect className="hatch-bg" width={6} height={6} /><line className="hatch-line" x1={0} y1={0} x2={0} y2={6} /></pattern></defs>
      ) : null}
      {edges}
      {rows}
    </svg>
  );
}
