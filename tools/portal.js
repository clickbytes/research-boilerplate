(() => {
  "use strict";
  const byId = (id) => document.getElementById(id);
  const parse = (id) => {
    try {
      return JSON.parse(byId(id)?.textContent || "{}");
    } catch {
      return {};
    }
  };
  const data = parse("portal-graph-data");
  const esc = (s) => String(s ?? "");
  const toggle = byId("theme-toggle");
  if (toggle) {
    let saved = "";
    try {
      saved = localStorage.getItem("portal-theme") || "";
    } catch {}
    if (saved) document.documentElement.dataset.theme = saved;
    toggle.addEventListener("click", () => {
      const next =
        document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      try {
        localStorage.setItem("portal-theme", next);
      } catch {}
    });
  }
  const kind = byId("kind-filter");
  const cards = [...document.querySelectorAll("#records .record-card")],
    search = byId("record-search"),
    filter = byId("status-filter"),
    count = byId("record-count");
  function applyFilter() {
    const q = (search?.value || "").trim().toLowerCase(),
      s = filter?.value || "";
    let n = 0;
    for (const card of cards) {
      const ok =
        (!kind?.value || kind.value === card.dataset.kind) &&
        (!q || (card.dataset.search || "").includes(q)) &&
        (!s || card.dataset.status === s);
      card.hidden = !ok;
      if (ok) n++;
    }
    if (count) count.value = `${n} record${n === 1 ? "" : "s"}`;
  }
  search?.addEventListener("input", applyFilter);
  filter?.addEventListener("change", applyFilter);
  kind?.addEventListener("change", applyFilter);
  function showTarget() {
    const target = byId(location.hash.slice(1));
    if (!target?.classList.contains("record-card")) return;
    if (target.hidden) {
      for (const input of [filter, search, kind]) if (input) input.value = "";
      applyFilter();
    }
    const details = target.querySelector("details");
    if (details) details.open = true;
    target.scrollIntoView({ block: "start" });
  }
  window.addEventListener("hashchange", showTarget);
  if (location.hash) showTarget();

  function svg(name, attrs = {}) {
    const e = document.createElementNS("http://www.w3.org/2000/svg", name);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v));
    return e;
  }
  function renderGraph() {
    const svgRoot = byId("dependency-graph"),
      list = byId("graph-list");
    if (!svgRoot || !data.nodes?.length) return;
    const nodes = data.nodes,
      cols = Math.min(5, Math.max(2, Math.ceil(Math.sqrt(nodes.length)))),
      w = cols * 116,
      h = Math.max(200, 68 * Math.ceil(nodes.length / cols)),
      byKey = new Map(
        nodes.map((n, i) => [
          n.id,
          { ...n, x: 30 + (i % cols) * 116, y: 38 + Math.floor(i / cols) * 68 },
        ]),
      );
    svgRoot.setAttribute("viewBox", `0 0 ${w} ${h}`);
    svgRoot.replaceChildren();
    const color = {
      claim: "#bb6044",
      source: "#276b57",
      question: "#71872f",
      iteration: "#9a6d9e",
      decision: "#507a9d",
      task: "#b17b35",
    };
    for (const e of data.edges || []) {
      const a = byKey.get(e.source),
        b = byKey.get(e.target);
      if (a && b) {
        const line = svg("line", {
          x1: a.x,
          y1: a.y,
          x2: b.x,
          y2: b.y,
          class: `graph-edge ${e.relation}`,
        });
        svgRoot.append(line);
      }
    }
    for (const n of nodes) {
      const p = byKey.get(n.id),
        g = svg("g", {
          class: "graph-node",
          tabindex: "0",
          role: "link",
          "aria-label": `${n.id}: ${n.title}`,
        });
      g.append(
        svg("circle", {
          cx: p.x,
          cy: p.y,
          r: 9,
          fill: color[n.kind] || "#748279",
        }),
      );
      const label = svg("text", { x: p.x + 13, y: p.y + 4 });
      label.textContent = n.id;
      g.append(label);
      g.addEventListener("click", () => (location.hash = n.id));
      g.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          location.hash = n.id;
        }
      });
      svgRoot.append(g);
    }
    if (list) {
      list.replaceChildren();
      for (const n of nodes) {
        const a = document.createElement("a");
        a.href = "#" + encodeURIComponent(n.id);
        a.textContent = n.id + " · " + n.title;
        list.append(a);
      }
      if (nodes.length < data.nodes.length) {
        const note = document.createElement("span");
        note.className = "empty";
        note.textContent = `Showing ${nodes.length} of ${data.nodes.length} graph nodes.`;
        list.append(note);
      }
    }
    let drag = null;
    svgRoot.addEventListener("pointerdown", (e) => {
      if (e.target.closest(".graph-node")) return;
      const v = svgRoot.viewBox.baseVal;
      drag = [e.clientX, e.clientY, v.x, v.y];
      svgRoot.setPointerCapture(e.pointerId);
    });
    svgRoot.addEventListener("pointermove", (e) => {
      if (!drag) return;
      const v = svgRoot.viewBox.baseVal,
        scale = v.width / svgRoot.clientWidth;
      v.x = drag[2] + (drag[0] - e.clientX) * scale;
      v.y = drag[3] + (drag[1] - e.clientY) * scale;
    });
    svgRoot.addEventListener("lostpointercapture", () => (drag = null));
    for (const [name, factor] of [
      ["Zoom in", 0.7],
      ["Zoom out", 1.4],
    ]) {
      const button = document.createElement("button");
      button.textContent = name;
      button.type = "button";
      button.addEventListener("click", () => {
        const v = svgRoot.viewBox.baseVal;
        if (v.width * factor < 100 || v.width * factor > w * 2) return;
        v.x += (v.width * (1 - factor)) / 2;
        v.y += (v.height * (1 - factor)) / 2;
        v.width *= factor;
        v.height *= factor;
      });
      byId("graph-reset")?.before(button);
    }
    const reset = byId("graph-reset");
    reset?.addEventListener("click", () => {
      svgRoot.setAttribute("viewBox", "0 0 " + w + " " + h);
      svgRoot.scrollIntoView({ block: "nearest", behavior: "smooth" });
    });
  }
  renderGraph();
  const dated = data.timeline || [],
    range = byId("year-range"),
    year = byId("year-value"),
    timeline = byId("timeline"),
    tlList = byId("timeline-list");
  function renderTimeline() {
    if (!timeline) return;
    if (!dated.length) {
      timeline.replaceChildren();
      const label = svg("text", { x: 20, y: 90, class: "timeline-label" });
      label.textContent = "No dated claim events recorded.";
      timeline.setAttribute("viewBox", "0 0 600 150");
      timeline.append(label);
      return;
    }
    const years = dated.map((x) => +x.year).filter(Number.isFinite),
      min = Math.min(...years),
      max = Math.max(...years),
      ratio = range ? Number(range.value) / 100 : 1,
      cut = min + (max - min) * ratio;
    if (year) year.textContent = Math.round(cut);
    timeline.setAttribute("viewBox", "0 0 600 220");
    timeline.replaceChildren();
    timeline.append(
      svg("line", {
        x1: 35,
        y1: 110,
        x2: 570,
        y2: 110,
        class: "timeline-stem",
      }),
    );
    const visible = dated.filter((x) => +x.year <= cut);
    visible.forEach((item, i) => {
      const x =
          40 + (max === min ? 265 : ((item.year - min) / (max - min)) * 520),
        y = 110 + (i % 2 ? 34 : -34);
      const dot = svg("circle", {
        cx: x,
        cy: y,
        r: 5,
        class: "timeline-dot",
        tabindex: "0",
      });
      dot.addEventListener("click", () => (location.hash = item.id));
      const label = svg("text", {
        x: x - 10,
        y: y + (y < 110 ? -10 : 22),
        class: "timeline-label",
      });
      label.textContent = String(item.year);
      timeline.append(dot, label);
    });
    if (tlList) {
      tlList.replaceChildren();
      visible.forEach((item) => {
        const a = document.createElement("a");
        a.href = "#" + encodeURIComponent(item.id);
        a.textContent = `${item.year} · ${item.title}`;
        tlList.append(a);
      });
    }
  }
  range?.addEventListener("input", renderTimeline);
  renderTimeline();
  const versions = parse("portal-version-data"),
    a = byId("version-a"),
    b = byId("version-b"),
    diff = byId("version-diff");
  function compare() {
    if (!diff || !versions.length) return;
    const newer = versions[+(b?.value || 0)],
      older = versions[+(a?.value || 0)];
    if (!newer || !older) {
      diff.textContent = "Select two releases to compare.";
      return;
    }
    const old = new Set((older.entries || []).map(String)),
      fresh = new Set((newer.entries || []).map(String));
    const added = [...fresh].filter((x) => !old.has(x)),
      removed = [...old].filter((x) => !fresh.has(x));
    diff.replaceChildren();
    const heading = document.createElement("p");
    heading.textContent = `${older.version} → ${newer.version}: ${added.length} added, ${removed.length} no longer listed`;
    diff.append(heading);
    for (const [label, items] of [
      ["Added", added],
      ["No longer listed", removed],
    ])
      if (items.length) {
        const h = document.createElement("strong");
        h.textContent = label;
        diff.append(h);
        const ul = document.createElement("ul");
        for (const item of items) {
          const li = document.createElement("li");
          li.textContent = item;
          ul.append(li);
        }
        diff.append(ul);
      }
  }
  a?.addEventListener("change", compare);
  b?.addEventListener("change", compare);
  if (b && versions.length > 1) b.value = String(versions.length - 1);
  compare();
})();
