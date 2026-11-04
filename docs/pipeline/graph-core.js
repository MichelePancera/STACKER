/*
 * The drawing engine shared by the graphs in this folder (pipeline-graph.js,
 * system-graph.js). A graph file only holds data, its "spec": columns, bands,
 * nodes, edges and optional regions. This file lays them out, draws them as an
 * SVG with a click-for-details panel, and holds the styles.
 *
 * Page use:  <div data-graph="pipeline"></div>
 *            <script src="graph-core.js"></script><script src="pipeline-graph.js"></script>
 * Node use (the layout check):  require("./graph-core.js").makeGraph(spec)
 *
 * Spec fields:
 *   cols   {key: x}           column centres
 *   lanes  [{col, kind, label}] column headers
 *   bands  [{label, from, to}] row ranges, drawn as alternating stripes
 *   nodes  [{id, col, row, kind, lines:[title, subtitle?], what, file, link?, linkText?}]
 *   edges  [{s, t, label, style?: flow|loop|feed, sdy?, tdy?, pts?, lab?}]
 *   regions [{label, x1, x2, from, to, kind}]  a dashed outline around a group
 *   width, nw, nh, top, rowH, bandGap, aria
 * Node kinds: human, agent, code, stack, git, ui, ext.
 */
(function (root) {
  "use strict";

  function makeGraph(spec) {
    var NW = spec.nw || 160, NH = spec.nh || 44, WIDTH = spec.width;
    var TOP = spec.top || 110, ROWH = spec.rowH || 72, BANDGAP = spec.bandGap == null ? 24 : spec.bandGap;
    var BANDS = spec.bands;
    function bandOf(r) { for (var i = 0; i < BANDS.length; i++) if (r >= BANDS[i].from && r <= BANDS[i].to) return i; return 0; }
    function rowY(r) { return TOP + r * ROWH + bandOf(r) * BANDGAP; }
    var lastRow = BANDS[BANDS.length - 1].to;
    var HEIGHT = rowY(lastRow) + NH / 2 + 34;

    var byId = {};
    spec.nodes.forEach(function (n) { n.x = spec.cols[n.col]; n.y = rowY(n.row); byId[n.id] = n; });

    // "y9" = row 9's centre, "y6+14" offsets, "top6" = top of a row-6 node,
    // "bot6" = its bottom, "gap4_5" = middle of the gap between rows 4 and 5.
    function yOf(v) {
      if (typeof v === "number") return v;
      var m;
      if ((m = /^y(\d+)([+-]\d+)?$/.exec(v))) return rowY(+m[1]) + (m[2] ? +m[2] : 0);
      if ((m = /^top(\d+)$/.exec(v))) return rowY(+m[1]) - NH / 2;
      if ((m = /^bot(\d+)$/.exec(v))) return rowY(+m[1]) + NH / 2;
      if ((m = /^gap(\d+)_(\d+)([+-]\d+)?$/.exec(v))) return (rowY(+m[1]) + rowY(+m[2])) / 2 + (m[3] ? +m[3] : 0);
      throw new Error("bad y " + v);
    }

    // Returns {d, samples, lx, ly, anchor} for an edge.
    function route(e) {
      var a = byId[e.s], b = byId[e.t], d, samples = [], lx, ly;
      if (!a || !b) throw new Error("edge to unknown node: " + e.s + " → " + e.t);
      if (e.pts) {
        var P = e.pts.map(function (p) { return [p[0], yOf(p[1])]; });
        d = "M" + P.map(function (p) { return p[0] + " " + p[1]; }).join(" L");
        for (var i = 0; i < P.length - 1; i++) for (var k = 0; k <= 20; k++) {
          var t = k / 20; samples.push([P[i][0] + (P[i + 1][0] - P[i][0]) * t, P[i][1] + (P[i + 1][1] - P[i][1]) * t]);
        }
        var mid = P[Math.floor((P.length - 1) / 2)], mid2 = P[Math.floor((P.length - 1) / 2) + 1];
        lx = (mid[0] + mid2[0]) / 2; ly = (mid[1] + mid2[1]) / 2;
      } else if (a.x === b.x) {
        var down = b.y > a.y;
        var x1 = a.x + (e.sdx || 0), y1 = a.y + (down ? NH / 2 : -NH / 2);
        var y2 = b.y + (down ? -NH / 2 : NH / 2);
        d = "M" + x1 + " " + y1 + " L" + x1 + " " + y2;
        for (var k2 = 0; k2 <= 20; k2++) samples.push([x1, y1 + (y2 - y1) * k2 / 20]);
        lx = x1; ly = (y1 + y2) / 2;
      } else {
        var right = b.x > a.x;
        var sx = a.x + (right ? NW / 2 : -NW / 2), sy = a.y + (e.sdy || 0);
        var tx = b.x + (right ? -NW / 2 : NW / 2), ty = b.y + (e.tdy || 0);
        var cx = (sx + tx) / 2;
        d = "M" + sx + " " + sy + " C" + cx + " " + sy + " " + cx + " " + ty + " " + tx + " " + ty;
        for (var k3 = 0; k3 <= 40; k3++) {
          var u = k3 / 40, v = 1 - u;
          samples.push([v * v * v * sx + 3 * v * v * u * cx + 3 * v * u * u * cx + u * u * u * tx,
                        v * v * v * sy + 3 * v * v * u * sy + 3 * v * u * u * ty + u * u * u * ty]);
        }
        lx = cx; ly = (sy + ty) / 2;
      }
      var anchor = "middle";
      if (e.lab) {
        if (e.lab[0] != null) lx = e.lab[0];
        if (e.lab[1] != null) ly = yOf(e.lab[1]);
        ly += e.lab[2] || 0;
        if (e.lab[3]) anchor = e.lab[3];
      }
      return { d: d, samples: samples, lx: lx, ly: ly, anchor: anchor };
    }

    function regionBox(r) {
      return { x1: r.x1, x2: r.x2, y1: rowY(r.from) - NH / 2 - (r.padTop || 26), y2: rowY(r.to) + NH / 2 + (r.padBottom || 12) };
    }

    return { spec: spec, NODES: spec.nodes, EDGES: spec.edges, REGIONS: spec.regions || [], BANDS: BANDS,
             COLS: spec.cols, NW: NW, NH: NH, WIDTH: WIDTH, HEIGHT: HEIGHT, rowY: rowY, yOf: yOf,
             route: route, regionBox: regionBox, byId: byId };
  }

  if (typeof module !== "undefined" && module.exports) { module.exports = { makeGraph: makeGraph }; return; }

  // ---------- drawing (browser only) ----------
  var SVGNS = "http://www.w3.org/2000/svg";
  function el(tag, attrs, parent) {
    var x = document.createElementNS(SVGNS, tag);
    for (var k in attrs) x.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(x);
    return x;
  }
  function textLines(parent, lines, x, y, cls, anchor, lh) {
    var t = el("text", { x: x, y: y, "text-anchor": anchor || "middle", "class": cls }, parent);
    lines.forEach(function (s, i) {
      var sp = el("tspan", { x: x, dy: i === 0 ? 0 : lh || 13 }, t);
      sp.textContent = s;
    });
    return t;
  }
  var KIND_NAME = { human: "Person", agent: "AI agent", code: "Code", stack: "STACK engine",
                    git: "GitHub / files", ui: "Screen", ext: "Outside system" };
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }

  function draw(host, name) {
    var g = makeGraph(registry[name]), spec = g.spec, NW = g.NW, NH = g.NH, byId = g.byId;
    host.classList.add("pg");
    var scroll = document.createElement("div"); scroll.className = "pg-scroll"; host.appendChild(scroll);
    var svg = el("svg", { viewBox: "0 0 " + g.WIDTH + " " + g.HEIGHT, role: "img", "aria-label": spec.aria || name }, scroll);
    var defs = el("defs", {}, svg);
    ["flow", "loop", "feed"].forEach(function (s) {
      var m = el("marker", { id: "pg-" + name + "-arrow-" + s, viewBox: "0 0 10 10", refX: "9", refY: "5",
        markerWidth: "7", markerHeight: "7", orient: "auto-start-reverse" }, defs);
      el("path", { d: "M0 0 L10 5 L0 10 z", "class": "pg-head pg-head-" + s }, m);
    });

    g.BANDS.forEach(function (b, i) {
      var top = (i === 0 ? g.rowY(b.from) - 58 : (g.rowY(g.BANDS[i - 1].to) + g.rowY(b.from)) / 2);
      var bottom = (i === g.BANDS.length - 1 ? g.HEIGHT - 6 : (g.rowY(b.to) + g.rowY(g.BANDS[i + 1].from)) / 2);
      el("rect", { x: 6, y: top, width: g.WIDTH - 12, height: bottom - top, rx: 10, "class": "pg-band pg-band-" + (i % 2) }, svg);
      var lt = el("text", { x: 16, y: top + 15, "class": "pg-bandlabel" }, svg); lt.textContent = b.label;
    });
    (spec.lanes || []).forEach(function (l) {
      var t = el("text", { x: spec.cols[l.col], y: 40, "text-anchor": "middle", "class": "pg-lane pg-k-" + l.kind }, svg);
      t.textContent = l.label;
    });
    g.REGIONS.forEach(function (r) {
      var b = g.regionBox(r);
      el("rect", { x: b.x1, y: b.y1, width: b.x2 - b.x1, height: b.y2 - b.y1, rx: 14, "class": "pg-region pg-k-" + (r.kind || "agent") }, svg);
      var t = el("text", { x: b.x1 + 12, y: b.y1 + 16, "class": "pg-regionlabel pg-k-" + (r.kind || "agent") }, svg);
      t.textContent = r.label;
    });

    var edgeEls = [], gE = el("g", {}, svg), gL = el("g", {}, svg);
    g.EDGES.forEach(function (e) {
      var r = g.route(e), style = e.style || "flow";
      var p = el("path", { d: r.d, "class": "pg-edge pg-" + style, "marker-end": "url(#pg-" + name + "-arrow-" + style + ")" }, gE);
      var lab = null, lines = [].concat(e.label || []);
      if (lines.length) lab = textLines(gL, lines, r.lx, r.ly + 3.5, "pg-elabel pg-l-" + style, r.anchor, 12);
      edgeEls.push({ e: e, path: p, lab: lab });
    });

    var nodeEls = {};
    g.NODES.forEach(function (n) {
      var ng = el("g", { "class": "pg-node pg-k-" + n.kind + (n.link ? " pg-haslink" : ""), tabindex: "0", role: "button",
        "aria-label": n.lines.join(" ") + ". " + n.what }, svg);
      el("rect", { x: n.x - NW / 2, y: n.y - NH / 2, width: NW, height: NH, rx: 7, "class": "pg-base" }, ng);
      el("rect", { x: n.x - NW / 2, y: n.y - NH / 2, width: NW, height: NH, rx: 7, "class": "pg-tint" }, ng);
      if (n.lines.length === 1) textLines(ng, n.lines, n.x, n.y + 4, "pg-t1");
      else {
        textLines(ng, [n.lines[0]], n.x, n.y - 3, "pg-t1");
        textLines(ng, [n.lines[1]], n.x, n.y + 12, "pg-t2");
      }
      nodeEls[n.id] = ng;
      ng.addEventListener("click", function () { select(n.id); });
      ng.addEventListener("keydown", function (ev) { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); select(n.id); } });
    });

    var panel = document.createElement("div"); panel.className = "pg-panel"; host.appendChild(panel);
    function idle() {
      panel.classList.remove("pg-active");
      panel.innerHTML = '<p class="pg-hint">' + esc(spec.hint || "Click any box to see what it does, which file holds it, and what it connects to. Click it again to show everything.") + "</p>";
    }
    var current = null;
    function select(id) {
      if (current === id) { current = null; svg.classList.remove("pg-sel"); clearOn(); idle(); return; }
      current = id; svg.classList.add("pg-sel"); clearOn(); panel.classList.add("pg-active");
      nodeEls[id].classList.add("pg-on");
      var ins = [], outs = [];
      edgeEls.forEach(function (x) {
        if (x.e.s === id || x.e.t === id) {
          x.path.classList.add("pg-on"); if (x.lab) x.lab.classList.add("pg-on");
          var other = x.e.s === id ? x.e.t : x.e.s; nodeEls[other].classList.add("pg-near");
          (x.e.s === id ? outs : ins).push({ other: other, label: [].concat(x.e.label || []).join(" ") });
        }
      });
      var n = byId[id];
      function list(items, arrow) {
        return items.map(function (it) {
          return '<li><button type="button" data-go="' + it.other + '">' + arrow + " " + esc(byId[it.other].lines.join(" ")) + "</button>" +
            (it.label ? " <span>" + esc(it.label) + "</span>" : "") + "</li>";
        }).join("");
      }
      panel.innerHTML =
        '<div class="pg-ph"><span class="pg-kind pg-k-' + n.kind + '">' + KIND_NAME[n.kind] + "</span><strong>" + esc(n.lines.join(" ")) + "</strong></div>" +
        "<p>" + esc(n.what) + "</p>" +
        (n.link ? '<p><a class="pg-link" href="' + esc(n.link) + '">' + esc(n.linkText || "Open in detail") + "</a></p>" : "") +
        '<p class="pg-file">' + esc(n.file) + "</p>" +
        (ins.length ? '<div class="pg-io"><b>Comes from</b><ul>' + list(ins, "←") + "</ul></div>" : "") +
        (outs.length ? '<div class="pg-io"><b>Goes to</b><ul>' + list(outs, "→") + "</ul></div>" : "");
      panel.querySelectorAll("[data-go]").forEach(function (b) {
        b.addEventListener("click", function () { select(b.getAttribute("data-go")); });
      });
    }
    function clearOn() {
      svg.querySelectorAll(".pg-on, .pg-near").forEach(function (x) { x.classList.remove("pg-on"); x.classList.remove("pg-near"); });
    }
    idle();
  }

  // The graphs' styles. They use the page's colour tokens (--human, --agent,
  // --code, --stack, --git, --ui, --ext and their -bg, --panel, --line...), so
  // a graph follows the page's light and dark themes.
  var CSS = [
    ".pg{display:flex;flex-direction:column;gap:.7rem}",
    ".pg-scroll{overflow-x:auto;border:1px solid var(--line);border-radius:12px;background:var(--panel)}",
    ".pg-scroll svg{display:block;width:100%;min-width:980px;height:auto}",
    ".pg-band-0{fill:var(--panel)}.pg-band-1{fill:var(--sunken)}",
    ".pg-bandlabel{font:500 11px var(--f-mono);fill:var(--faint);letter-spacing:.05em}",
    ".pg-lane{font:600 13px var(--f-body);fill:var(--c)}",
    ".pg-region{fill:none;stroke:var(--c);stroke-width:1.5;stroke-dasharray:7 5;opacity:.75}",
    ".pg-regionlabel{font:600 11.5px var(--f-mono);fill:var(--c);letter-spacing:.04em}",
    ".pg-k-human{--c:var(--human);--cb:var(--human-bg)}.pg-k-agent{--c:var(--agent);--cb:var(--agent-bg)}",
    ".pg-k-code{--c:var(--code);--cb:var(--code-bg)}.pg-k-stack{--c:var(--stack);--cb:var(--stack-bg)}.pg-k-git{--c:var(--git);--cb:var(--git-bg)}",
    ".pg-k-ui{--c:var(--ui,var(--code));--cb:var(--ui-bg,var(--code-bg))}.pg-k-ext{--c:var(--ext,var(--soft));--cb:var(--ext-bg,var(--sunken))}",
    ".pg-node{cursor:pointer;outline:none;transition:opacity .15s}",
    ".pg-node .pg-base{fill:var(--panel)}.pg-node .pg-tint{fill:var(--cb);stroke:var(--c);stroke-width:1.2}",
    ".pg-node.pg-haslink .pg-tint{stroke-width:2.2}",
    ".pg-node:hover .pg-tint,.pg-node:focus-visible .pg-tint{stroke-width:2.8}",
    ".pg-t1{font:600 12.5px var(--f-body);fill:var(--ink)}.pg-t2{font:400 10.5px var(--f-mono);fill:var(--soft)}",
    ".pg-edge{fill:none;stroke:var(--soft);stroke-width:1.4;transition:opacity .15s}",
    ".pg-loop{stroke:var(--bad);stroke-dasharray:6 4}.pg-feed{stroke:var(--line2);stroke-dasharray:2 3}",
    ".pg-head-flow{fill:var(--soft)}.pg-head-loop{fill:var(--bad)}.pg-head-feed{fill:var(--line2)}",
    ".pg-elabel{font:400 10.5px var(--f-body);fill:var(--soft);paint-order:stroke;stroke:var(--panel);stroke-width:4px;stroke-linejoin:round;transition:opacity .15s}",
    ".pg-l-loop{fill:var(--bad)}.pg-l-feed{fill:var(--faint)}",
    "svg.pg-sel .pg-node:not(.pg-on):not(.pg-near){opacity:.22}",
    "svg.pg-sel .pg-edge:not(.pg-on),svg.pg-sel .pg-elabel:not(.pg-on){opacity:.1}",
    "svg.pg-sel .pg-edge.pg-on{stroke-width:2.4}.pg-node.pg-on .pg-tint{stroke-width:3}",
    "body[data-focus=human] .pg-node:not(.pg-k-human),body[data-focus=agent] .pg-node:not(.pg-k-agent),body[data-focus=code] .pg-node:not(.pg-k-code),body[data-focus=stack] .pg-node:not(.pg-k-stack),body[data-focus=git] .pg-node:not(.pg-k-git),body[data-focus=ui] .pg-node:not(.pg-k-ui),body[data-focus=ext] .pg-node:not(.pg-k-ext){opacity:.2}",
    ".pg-panel.pg-active{position:sticky;bottom:12px;box-shadow:0 6px 24px rgba(0,0,0,.14)}",
    ".pg-panel{background:var(--panel);border:1px solid var(--line2);border-radius:10px;padding:.8rem 1rem;display:flex;flex-direction:column;gap:.45rem;font-size:.88rem;max-height:46vh;overflow:auto}",
    ".pg-panel p{margin:0}.pg-hint{color:var(--soft)}",
    ".pg-ph{display:flex;gap:.6rem;align-items:baseline;flex-wrap:wrap}",
    ".pg-kind{font:500 .66rem var(--f-mono);text-transform:uppercase;letter-spacing:.06em;color:var(--c)}",
    ".pg-file{font-family:var(--f-mono);font-size:.74rem;color:var(--faint);overflow-wrap:anywhere}",
    ".pg-link{font-weight:600;color:var(--code)}",
    ".pg-io ul{margin:.2rem 0 0;padding:0;list-style:none;display:flex;flex-direction:column;gap:.15rem}",
    ".pg-io button{font:inherit;font-weight:600;background:none;border:0;padding:0;color:var(--code);cursor:pointer;text-align:left}",
    ".pg-io button:focus-visible{outline:2px solid var(--code);outline-offset:2px}.pg-io span{color:var(--soft)}",
    "@media (prefers-reduced-motion: reduce){.pg-node,.pg-edge,.pg-elabel{transition:none}}"
  ].join("\n");

  var registry = {}, started = false;
  function drawAll() {
    if (!document.getElementById("pg-style")) {
      var st = document.createElement("style"); st.id = "pg-style"; st.textContent = CSS; document.head.appendChild(st);
    }
    document.querySelectorAll("[data-graph]:not(.pg)").forEach(function (host) {
      var name = host.getAttribute("data-graph");
      if (registry[name]) draw(host, name);
    });
  }
  root.StackGraphs = {
    register: function (name, spec) {
      registry[name] = spec;
      if (started) drawAll();
    }
  };
  function start() { started = true; drawAll(); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})(this);
