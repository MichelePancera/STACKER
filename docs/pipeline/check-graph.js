// Checks the hand layout of every graph in this folder: no arrow runs through
// a box that isn't one of its two ends, no label sits on a box or on another
// label, no two boxes share a cell, every box stays inside its region's outline.
// Run: node docs/pipeline/check-graph.js   (exit code 1 when something overlaps)
"use strict";
const { makeGraph } = require("./graph-core.js");
const GRAPHS = { pipeline: require("./pipeline-graph.js"), system: require("./system-graph.js") };

const PAD = 3;
let failed = false;
for (const [name, spec] of Object.entries(GRAPHS)) {
  const g = makeGraph(spec);
  const rects = g.NODES.map(n => ({ id: n.id, x1: n.x - g.NW / 2, x2: n.x + g.NW / 2, y1: n.y - g.NH / 2, y2: n.y + g.NH / 2 }));
  const inside = (r, x, y, pad) => x > r.x1 - pad && x < r.x2 + pad && y > r.y1 - pad && y < r.y2 + pad;
  const overlap = (a, b) => a.x1 < b.x2 && a.x2 > b.x1 && a.y1 < b.y2 && a.y2 > b.y1;
  const problems = [];
  const ids = new Set(g.NODES.map(n => n.id));
  for (const e of g.EDGES) for (const end of [e.s, e.t]) if (!ids.has(end)) problems.push(`edge names unknown node ${end}`);
  if (problems.length) { console.log(name + ":\n" + problems.join("\n")); failed = true; continue; }

  const labels = [];
  for (const e of g.EDGES) {
    const r = g.route(e);
    for (const rect of rects) {
      if (rect.id === e.s || rect.id === e.t) continue;
      if (r.samples.some(([x, y]) => inside(rect, x, y, PAD))) problems.push(`arrow ${e.s}→${e.t} crosses box ${rect.id}`);
    }
    const lines = [].concat(e.label || []);
    if (!lines.length) continue;
    const w = Math.max(...lines.map(s => s.length)) * 5.6, h = lines.length * 12;
    let x1 = r.lx - w / 2;
    if (r.anchor === "end") x1 = r.lx - w;
    if (r.anchor === "start") x1 = r.lx;
    const box = { id: `${e.s}→${e.t}`, x1, x2: x1 + w, y1: r.ly - 6, y2: r.ly - 6 + h };
    for (const rect of rects) if (overlap(box, rect)) problems.push(`label of ${box.id} sits on box ${rect.id}`);
    for (const other of labels) if (overlap(box, other)) problems.push(`label of ${box.id} overlaps label of ${other.id}`);
    if (box.x1 < 8 || box.x2 > g.WIDTH - 8) problems.push(`label of ${box.id} leaves the drawing`);
    labels.push(box);
  }
  const seen = new Set();
  for (const n of g.NODES) { const k = n.col + "/" + n.row; if (seen.has(k)) problems.push(`two boxes at ${k}`); seen.add(k); }
  for (const reg of g.REGIONS) {
    const b = g.regionBox(reg);
    const title = { x1: b.x1 + 6, x2: b.x1 + 12 + reg.label.length * 7, y1: b.y1 + 4, y2: b.y1 + 20 };
    for (const rect of rects) {
      if (overlap(title, rect)) problems.push(`region title "${reg.label}" sits on box ${rect.id}`);
      const straddles = overlap(rect, b) && !(rect.x1 >= b.x1 && rect.x2 <= b.x2 && rect.y1 >= b.y1 && rect.y2 <= b.y2);
      if (straddles) problems.push(`box ${rect.id} straddles region "${reg.label}"`);
    }
    for (const l of labels) if (overlap(title, l)) problems.push(`region title "${reg.label}" overlaps label of ${l.id}`);
  }
  console.log(`${name}: ${g.NODES.length} boxes, ${g.EDGES.length} arrows` + (problems.length ? "" : ", no overlaps"));
  if (problems.length) { console.log(problems.map(p => "  " + p).join("\n")); failed = true; }
}
process.exit(failed ? 1 : 0);
