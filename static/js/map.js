/* Understanding map: an inline SVG prerequisite graph.
 * Layout: concepts are arranged in columns by prerequisite depth (left to right).
 * Each node shows its name AND its result as text plus an icon, so colour is
 * never the only signal. Edges point from a prerequisite to the dependent concept.
 * Everything is derived from the concept list passed in (content.json). */
(function () {
  "use strict";

  const SVG_NS = "http://www.w3.org/2000/svg";
  const NODE_W = 128;
  const NODE_H = 60;
  const COL_GAP = 34;
  const ROW_GAP = 16;
  const PAD = 10;
  const ICONS = { understood: "✓", memorized_maybe: "?", foundation_gap: "!", untested: "–" };

  function svgEl(name, attrs, text) {
    const node = document.createElementNS(SVG_NS, name);
    Object.keys(attrs || {}).forEach(function (key) { node.setAttribute(key, attrs[key]); });
    if (text !== undefined) node.textContent = text;
    return node;
  }

  /** Split a label into at most `maxLines` lines of about `maxChars` characters. */
  function wrap(text, maxChars, maxLines) {
    const words = String(text).split(/\s+/).filter(Boolean);
    const lines = [];
    let line = "";
    words.forEach(function (word) {
      if (!line) { line = word; }
      else if ((line + " " + word).length <= maxChars) { line += " " + word; }
      else { lines.push(line); line = word; }
    });
    if (line) lines.push(line);
    if (lines.length > maxLines) {
      lines.length = maxLines;
      lines[maxLines - 1] = lines[maxLines - 1].slice(0, Math.max(1, maxChars - 1)) + "…";
    }
    return lines;
  }

  /** Depth = length of the longest prerequisite chain below a concept. */
  function computeDepths(concepts) {
    const byId = {};
    concepts.forEach(function (c) { byId[c.id] = c; });
    const depth = {};
    function visit(id, guard) {
      if (depth[id] !== undefined) return depth[id];
      if (guard[id]) return 0; // cycle protection (content validation already rejects cycles)
      guard[id] = true;
      const parents = (byId[id].requires || []).filter(function (r) { return byId[r]; });
      depth[id] = parents.length ? 1 + Math.max.apply(null, parents.map(function (p) { return visit(p, guard); })) : 0;
      return depth[id];
    }
    concepts.forEach(function (c) { visit(c.id, {}); });
    return { byId: byId, depth: depth };
  }

  function computeLayout(concepts) {
    const info = computeDepths(concepts);
    const columns = [];
    concepts.forEach(function (c) {
      const d = info.depth[c.id];
      (columns[d] = columns[d] || []).push(c.id);
    });
    const maxRows = Math.max.apply(null, columns.map(function (col) { return col.length; }));
    const spacing = NODE_H + ROW_GAP;
    const totalH = maxRows * spacing - ROW_GAP;
    const centerY = {};

    columns.forEach(function (ids) {
      if (ids.length === maxRows) {
        ids.forEach(function (id, i) { centerY[id] = NODE_H / 2 + i * spacing; });
        return;
      }
      const wanted = ids.map(function (id) {
        const parents = (info.byId[id].requires || []).filter(function (r) { return centerY[r] !== undefined; });
        const want = parents.length
          ? parents.reduce(function (sum, p) { return sum + centerY[p]; }, 0) / parents.length
          : totalH / 2;
        return { id: id, want: want };
      }).sort(function (a, b) { return a.want - b.want; });

      let previous = -Infinity;
      wanted.forEach(function (item) {
        item.y = Math.max(item.want, previous + spacing, NODE_H / 2);
        previous = item.y;
      });
      const overflow = wanted[wanted.length - 1].y - (totalH - NODE_H / 2);
      if (overflow > 0) wanted.forEach(function (item) { item.y -= overflow; });
      wanted.forEach(function (item) { centerY[item.id] = item.y; });
    });

    const positions = {};
    columns.forEach(function (ids, colIndex) {
      ids.forEach(function (id) {
        positions[id] = { col: colIndex, x: PAD + colIndex * (NODE_W + COL_GAP), y: PAD + centerY[id] - NODE_H / 2 };
      });
    });
    return {
      positions: positions,
      depth: info.depth,
      width: PAD * 2 + columns.length * NODE_W + (columns.length - 1) * COL_GAP,
      height: PAD * 2 + totalH
    };
  }

  /**
   * concepts: [{id, name, name_bn, requires}]
   * states:   { conceptId: "understood" | "memorized_maybe" | "foundation_gap" }  (missing = not tested)
   * options:  { ui: "en" | "bn", label: function(stateKey) -> text, description: text }
   */
  function render(concepts, states, options) {
    const useBn = options.ui === "bn";
    const layout = computeLayout(concepts);
    const svg = svgEl("svg", {
      "class": "map-svg",
      viewBox: "0 0 " + layout.width + " " + layout.height,
      role: "img",
      "aria-labelledby": "map-title map-desc",
      focusable: "false"
    });

    const summary = concepts.map(function (c) {
      return (useBn ? c.name_bn : c.name) + ": " + options.label(states[c.id] || "untested");
    }).join("; ");
    svg.appendChild(svgEl("title", { id: "map-title" }, options.title));
    svg.appendChild(svgEl("desc", { id: "map-desc" }, options.description + " " + summary + "."));

    const defs = svgEl("defs");
    const marker = svgEl("marker", {
      id: "map-arrow", viewBox: "0 0 10 10", refX: "9", refY: "5",
      markerWidth: "7", markerHeight: "7", orient: "auto"
    });
    marker.appendChild(svgEl("path", { d: "M0 0 L10 5 L0 10 z", "class": "map-arrow" }));
    defs.appendChild(marker);
    svg.appendChild(defs);

    // Edges first so nodes are painted on top of them.
    concepts.forEach(function (concept) {
      (concept.requires || []).forEach(function (requiredId) {
        const from = layout.positions[requiredId];
        const to = layout.positions[concept.id];
        if (!from || !to) return;
        const x0 = from.x + NODE_W;
        const y0 = from.y + NODE_H / 2;
        const x1 = to.x - 2;
        const y1 = to.y + NODE_H / 2;
        const dx = x1 - x0;
        // Edges that skip a column bow downward so they do not run through the node in between.
        const bow = to.col - from.col > 1 ? 70 : 0;
        const d = "M" + x0 + " " + y0 +
          " C" + (x0 + dx * 0.5) + " " + (y0 + bow) +
          " " + (x1 - dx * 0.5) + " " + (y1 + bow) +
          " " + x1 + " " + y1;
        svg.appendChild(svgEl("path", { d: d, "class": "map-edge", "marker-end": "url(#map-arrow)" }));
      });
    });

    concepts.forEach(function (concept) {
      const pos = layout.positions[concept.id];
      const stateKey = states[concept.id] || "untested";
      const name = useBn ? concept.name_bn : concept.name;
      const group = svgEl("g", {
        "class": "map-node node-" + stateKey,
        transform: "translate(" + pos.x + " " + pos.y + ")"
      });
      group.appendChild(svgEl("title", {}, name + ": " + options.label(stateKey)));
      group.appendChild(svgEl("rect", { width: NODE_W, height: NODE_H, rx: 9, ry: 9 }));

      const lines = wrap(name, useBn ? 14 : 17, 2);
      const firstBaseline = lines.length === 1 ? 24 : 19;
      lines.forEach(function (line, i) {
        group.appendChild(svgEl("text", { x: NODE_W / 2, y: firstBaseline + i * 14, "text-anchor": "middle", "class": "map-name" }, line));
      });
      group.appendChild(svgEl("text", { x: NODE_W / 2, y: 51, "text-anchor": "middle", "class": "map-state" },
        ICONS[stateKey] + " " + options.label(stateKey)));
      svg.appendChild(group);
    });

    return svg;
  }

  window.BujhiMap = { render: render, icons: ICONS };
})();