/* Learning map: concepts grouped into levels by prerequisite depth.
 * A concept sits one level below the deepest prerequisite it builds on.
 * Each card shows the concept's status as an icon AND words (never colour alone) and
 * says which concepts it builds on, so no arrows or crossing lines are needed and the
 * layout works at any width. Selecting a card starts practice on that concept.
 * Everything is derived from the concept list passed in (content.json). */
(function () {
  "use strict";

  const ICONS = { understood: "✓", memorized_maybe: "?", foundation_gap: "!", untested: "–" };

  /** depth = length of the longest prerequisite chain; levels[d] = concepts at depth d. */
  function levelsOf(concepts) {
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
    const levels = [];
    concepts.forEach(function (c) { (levels[depth[c.id]] = levels[depth[c.id]] || []).push(c); });
    return { depth: depth, levels: levels, byId: byId };
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  /**
   * concepts: [{id, name, name_bn, requires}]
   * states:   { conceptId: "understood" | "memorized_maybe" | "foundation_gap" }  (missing = not tested)
   * options:  { ui, t, onPractise(conceptId) }
   */
  function render(concepts, states, options) {
    const t = options.t;
    const useBn = options.ui === "bn";
    const info = levelsOf(concepts);
    const nameOf = function (c) { return useBn ? c.name_bn : c.name; };

    const root = el("div", "map");
    info.levels.forEach(function (items, index) {
      const section = el("section", "map-level");
      const headingId = "map-level-" + index;
      section.setAttribute("aria-labelledby", headingId);
      const heading = el("h2", "map-level-title", t("map.level", { n: index + 1 }));
      heading.id = headingId;
      section.appendChild(heading);

      const list = el("ul", "map-cards");
      items.forEach(function (concept) {
        const stateKey = states[concept.id] || "untested";
        const requires = (concept.requires || []).filter(function (r) { return info.byId[r]; });
        const buildsOn = requires.length
          ? t("map.builds", { names: requires.map(function (r) { return nameOf(info.byId[r]); }).join(", ") })
          : t("map.start");

        const button = el("button", "concept-card state-" + stateKey);
        button.type = "button";
        button.setAttribute("data-concept", concept.id);
        button.appendChild(el("span", "concept-icon", ICONS[stateKey])).setAttribute("aria-hidden", "true");
        const body = el("span", "concept-body");
        body.appendChild(el("span", "concept-name", nameOf(concept)));
        body.appendChild(el("span", "concept-status", t("state." + stateKey)));
        body.appendChild(el("span", "concept-builds", buildsOn));
        button.appendChild(body);
        button.addEventListener("click", function () { options.onPractise(concept.id); });

        const item = el("li");
        item.appendChild(button);
        list.appendChild(item);
      });
      section.appendChild(list);
      root.appendChild(section);
    });
    return root;
  }

  window.BujhiMap = { render: render, levels: levelsOf, icons: ICONS };
})();