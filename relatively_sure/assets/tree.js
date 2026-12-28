"use strict";
/* The thread tree. Oldest at the top, years down the side, one coloured thread for
   each line of ancestors, all running down to the person the tree starts from. */
(() => {
  const { home, people } = JSON.parse(document.getElementById("family").textContent);
  const box = document.querySelector(".tree"), scroll = document.querySelector(".scroll"), years = document.querySelector(".years");
  const linesOut = document.getElementById("lines"), less = document.getElementById("less"), more = document.getElementById("more"), back = document.getElementById("back");
  const YARN = ["#e3b34a", "#c98b36", "#a9b45c", "#6f9c6b", "#7fb7be", "#b9cbd0", "#b58fc0", "#d0785f", "#dcc7a0", "#8a9fd0", "#cf9aa6", "#93b59a"];
  const DASH = { dashed: "7 6", dotted: "1.5 7" }, PALE = "#8d9a90", LEVELS = ["solid", "unsaid", "dashed", "dotted"];
  const AIR = 34;
  const kids = {}, small = () => matchMedia("(max-width:760px)").matches;
  for (const [id, p] of Object.entries(people)) for (const q of [p.f, p.m]) if (q) (kids[q] ||= []).push(id);

  let focus = home, split = 0;

  const parentsOf = id => [people[id].f, people[id].m].filter(Boolean);
  const depths = new Map();
  const deepest = id => {
    if (!people[id]) return 0;
    if (!depths.has(id)) {
      depths.set(id, 0);   // stands in while we look, so a loop in the notes ends here
      depths.set(id, 1 + Math.max(0, ...parentsOf(id).map(deepest)));
    }
    return depths.get(id);
  };

  /* ---- which people, and how they join ----
     Up to `split` generations back everybody gets a column. Beyond that each column
     carries on upwards as couples, so a line can reach 1750 without getting wider. */
  function grow(ids, depth, sure, seen) {
    const node = { ids, depth, sure, up: [], twigs: [], sides: [] };
    const from = ids.filter(id => parentsOf(id).some(q => !seen.has(q)));
    const next = new Set([...seen, ...ids]);
    if (!from.length) {
      if (depth <= 1 && !people[ids[0]].h) node.up.push({ ids: [], depth: depth + 1, sure: "dotted", up: [], twigs: [], sides: [], gap: true });
      return node;
    }
    ids = node.ids = [from[0], ...ids.filter(q => q !== from[0])];   // the line above belongs to the first name
    const id = from[0], pair = parentsOf(id).filter(q => !next.has(q));
    const how = q => (q === people[id].f ? people[id].sf : people[id].sm) || "unsaid";
    const goesOn = q => parentsOf(q).length > 0;
    node.sides = from.slice(1);
    if (pair.length === 2 && depth >= 1 && (depth >= split || !(goesOn(pair[0]) && goesOn(pair[1])))) {
      node.up.push(grow(pair, depth + 1, LEVELS[Math.max(...pair.map(q => LEVELS.indexOf(how(q))))], next));
    } else for (const q of pair) node.up.push(grow([q], depth + 1, how(q), next));
    node.up.forEach(u => { u.child = id; });
    if (ids.length === 1 && (!small() || !depth)) {
      node.twigs = Object.keys(people).filter(q => q !== id && people[q].t && !next.has(q) && parentsOf(q).some(x => pair.includes(x)));
    }
    return node;
  }
  const all = (node, out = []) => {  out.push(node); node.up.forEach(n => all(n, out)); return out; };

  /* ---- what each one looks like ---- */
  function label(id, cls) {
    const p = people[id], name = (cls === "me" || cls === "twig sib") && p.k ? p.k : p.n;
    const el = document.createElement(p.u ? "a" : "span");
    if (p.u) el.href = p.u; else el.className = "nm";
    if (p.i && cls !== "pair") {
      const img = document.createElement("img");
      img.src = p.i; img.alt = ""; if (p.o) img.style.objectPosition = p.o;
      el.append(img);
    }
    el.append(name);
    return el;
  }
  function button(text, act) {
    const b = document.createElement("button");
    b.type = "button"; b.textContent = text; b.addEventListener("click", act);
    return b;
  }
  const unseen = text => { const s = document.createElement("span"); s.className = "vh"; s.textContent = text; return s; };
  // what the threads say to somebody who cannot see them
  const role = node => {
    const c = people[node.child], how = node.ids.map(q => (q === c.f ? c.sfw : c.smw) || "not rated");
    const what = node.ids.length > 1 ? "Parents" : node.ids[0] === c.f ? "Father" : "Mother";
    return `${what} of ${c.n}, ${[...new Set(how)].join(" and ")}: `;
  };
  const first = id => people[id].k || people[id].n.split(" ")[0];
  function draw(node) {
    const el = document.createElement("div");
    const cls = node.gap ? "gap" : node.twig ? (node.depth ? "twig" : "twig sib") : node.depth === 0 ? "me" : node.depth <= 2 && node.ids.length === 1 ? "near" : "";
    el.className = "n " + cls + (node.ids.length && people[node.ids[0]].h ? " hid" : "");
    if (node.gap) el.textContent = "Parents not found yet";
    if (node.child) el.append(unseen(role(node)));
    node.ids.forEach((id, i) => {
      if (i) { const and = document.createElement("span"); and.className = "y"; and.textContent = "and"; el.append(and); }
      el.append(label(id, node.ids.length > 1 ? "pair" : cls));
      if (node.sides.includes(id)) {
        const b = button(first(id) + "’s side", () => go(id)), sure = [people[id].f && people[id].sf, people[id].m && people[id].sm].filter(Boolean);
        b.className = LEVELS[Math.max(0, ...sure.map(s => LEVELS.indexOf(s)))];
        b.setAttribute("aria-label", "See the parents of " + people[id].n); el.append(b);
      }
    });
    const when = node.ids.map(id => people[id].y).filter(Boolean);
    if (when.length) { const y = document.createElement("span"); y.className = "y"; y.textContent = when.map((w, i) => i && when[0].startsWith("about ") ? w.replace("about ", "") : w).join(", "); el.append(y); }
    if (node.depth === 0 && kids[node.ids[0]]) {
      const k = document.createElement("div"); k.className = "kids"; k.append("Children ");
      kids[node.ids[0]].forEach(id => k.append(button(node.twig ? first(id) : people[id].k || people[id].n, () => go(id))));
      el.append(k);
    }
    box.append(el);
    if (cls === "me") {
      // a long surname shrinks until it fits the screen
      const nm = el.querySelector("a,.nm");
      for (let size = parseFloat(getComputedStyle(nm).fontSize); size > 20 && el.offsetWidth > scroll.clientWidth - 24; size -= 2) nm.style.fontSize = size + "px";
    }
    node.el = el; node.w = el.offsetWidth; node.h = el.offsetHeight;
  }

  /* ---- left to right ----
     Heights are settled first, so branches can be pushed together until their names
     would really touch. A short branch tucks in underneath a long one. */
  function boxes(node, x, out) {
    const put = (n, at) => out.push([at - n.w / 2, at + n.w / 2, n.y - n.h / 2, n.y + n.h / 2]);
    put(node, x);
    for (const t of node.twigNodes) put(t, x + t.dx);
    for (const u of node.up) {
      const top = u.y + u.h / 2, foot = node.y - node.h / 2, from = x + u.dx;
      for (let i = 0; i < 6; i++) {
        const k = i / 5, at = from + (x - from) * k * k * (3 - 2 * k), y = top + (foot - top) * k;
        out.push([at - 9, at + 9, y - 8, y + 8]);
      }
      boxes(u, from, out);
    }
    return out;
  }
  const push = (left, right, gap) => {
    let by = -1e9;
    for (const a of left) for (const b of right) if (a[2] < b[3] + 5 && b[2] < a[3] + 5) by = Math.max(by, a[1] - b[0] + gap);
    return by;
  };
  function spread(node) {
    const gap = small() ? 5 : 14;
    node.up.forEach(spread);
    let placed = [];
    node.up.forEach((u, i) => {
      const mine = boxes(u, 0, []);
      u.dx = i ? Math.max(push(placed, mine, gap), node.up[i - 1].dx + 40) : 0;
      placed = placed.concat(mine.map(b => [b[0] + u.dx, b[1] + u.dx, b[2], b[3]]));
    });
    if (node.up.length) {
      const mid = (node.up[0].dx + node.up[node.up.length - 1].dx) / 2;
      node.up.forEach(u => { u.dx -= mid; });
    }
    const twigs = node.twigNodes; node.twigNodes = [];
    for (const t of twigs) {
      const so = boxes(node, 0, []), own = [[-t.w / 2, t.w / 2, t.y - t.h / 2, t.y + t.h / 2]];
      const last = node.twigNodes[node.twigNodes.length - 1];
      t.dx = Math.max(push(so, own, gap), last ? last.dx + last.w / 2 + gap + t.w / 2 : node.w / 2 + gap + t.w / 2);
      node.twigNodes.push(t);
    }
  }
  function place(node, x) {
    node.x = x;
    node.twigNodes.forEach(t => { t.x = x + t.dx; });
    node.up.forEach(n => place(n, x + n.dx));
  }

  /* ---- top to bottom: a scale of years that stretches where names need the room ---- */
  const after = node => {
    // nobody at the foot has a year: count forward from the ones above
    const above = node.up.map(u => { const b = u.ids.map(id => people[id].b).filter(Boolean); return b.length ? Math.max(...b) : u.up.length ? after(u) : 0; });
    return Math.max(0, ...above) + 30 || 1950;
  };
  function date(node, child) {
    const known = node.ids.map(id => people[id].b).filter(Boolean);
    const guess = child === undefined ? (kids[node.ids[0]] || []).map(k => people[k].b).filter(Boolean).map(b => b - 30)[0] ?? after(node) : child - 30;
    node.year = known.length ? Math.min(...known) : guess;
    if (child !== undefined) node.year = Math.min(node.year, child - 12);
    node.up.forEach(n => date(n, node.year));
    node.twigNodes.forEach(t => { t.year = Math.max(people[t.ids[0]].b || node.year, (node.up[0] ? node.up[0].year : node.year - 30) + 12); });
  }
  function scale(nodes, rate) {
    const pairs = [];
    for (const n of nodes) for (const u of n.up) {
      pairs.push([u.year, n.year, u.h / 2 + n.h / 2 + AIR]);
      for (const t of n.twigNodes) pairs.push([u.year, t.year, u.h / 2 + t.h / 2 + AIR]);
    }
    const marks = [...new Set(nodes.flatMap(n => [n.year, ...n.twigNodes.map(t => t.year)]))].sort((a, b) => a - b);
    const y = new Map(); let before = null;
    for (const m of marks) {
      let at = before === null ? 0 : y.get(before) + (m - before) * rate;
      for (const [from, to, need] of pairs) if (to === m) at = Math.max(at, y.get(from) + need);
      y.set(m, at); before = m;
    }
    const lift = Math.max(...nodes.map(n => n.h / 2 - y.get(n.year))) + 14;
    for (const m of marks) y.set(m, y.get(m) + lift);
    const read = when => {
      for (let i = 1; i < marks.length; i++) if (when >= marks[i - 1] && when <= marks[i]) {
        const a = marks[i - 1], b = marks[i];
        return y.get(a) + (y.get(b) - y.get(a)) * (when - a) / (b - a);
      }
      return null;
    };
    return { y, read, first: marks[0], last: marks[marks.length - 1] };
  }

  /* ---- the threads ---- */
  function threads(root) {
    const ends = all(root).filter(n => !n.up.length);
    let colour = 0;
    ends.forEach(n => { n.yarn = [n.gap ? PALE : YARN[colour++ % YARN.length]]; });
    (function gather(n) { n.up.forEach(gather); if (n.up.length) n.yarn = n.up.flatMap(u => u.yarn); })(root);
    let out = "";
    const strand = (x1, y1, x2, y2, colour, sure) => {
      const h = (y2 - y1) * .52, f = v => v.toFixed(1);
      out += `<path d="M${f(x1)} ${f(y1)}C${f(x1)} ${f(y1 + h)} ${f(x2)} ${f(y2 - h)} ${f(x2)} ${f(y2)}" stroke="${colour}"${sure === "unsaid" ? ' class="unsaid"' : ""}${DASH[sure] ? ` stroke-dasharray="${DASH[sure]}" stroke-linecap="${sure === "dotted" ? "round" : "butt"}"` : ""}/>`;
    };
    const lay = n => {
      const step = m => Math.min(4.3, 74 / m.yarn.length), off = (m, i) => (i - (m.yarn.length - 1) / 2) * step(m);
      let i = 0;
      for (const u of n.up) {
        const sure = u.sure;
        u.yarn.forEach((c, j) => strand(u.x + off(u, j), u.y + u.h / 2, n.x + off(n, i++), n.y - n.h / 2, c, sure));
        for (const t of n.twigNodes) {
          if (!u.ids.some(q => parentsOf(t.ids[0]).includes(q))) continue;   // a half brother has only one of them
          const k = n.up.indexOf(u), own = (u.ids.includes(people[t.ids[0]].f) ? people[t.ids[0]].sf : people[t.ids[0]].sm) || "unsaid";
          strand(u.x + off(u, u.yarn.length - 1) + 3, u.y + u.h / 2, t.x + (k - (n.up.length - 1) / 2) * 4.3, t.y - t.h / 2, u.yarn[u.yarn.length - 1], own);
        }
        lay(u);
      }
    };
    lay(root);
    return out;
  }

  function render() {
    box.textContent = ""; box.style.width = "";
    const root = grow([focus], 0, "solid", new Set()), nodes = all(root);
    nodes.forEach(draw);
    for (const n of nodes) { n.twigNodes = n.twigs.map(id => ({ ids: [id], depth: n.depth, up: [], twigs: [], sides: [], twigNodes: [], twig: true })); n.twigNodes.forEach(draw); }
    date(root);
    const line = scale(nodes, small() ? 1.3 : 2);
    const every = nodes.flatMap(n => [n, ...n.twigNodes]);
    every.forEach(n => { n.y = line.y.get(n.year); });
    spread(root);
    const span = boxes(root, 0, []), left = -Math.min(...span.map(b => b[0])), right = Math.max(...span.map(b => b[1]));
    return { root, nodes, every, line, left, width: left + right };
  }
  const margin = () => small() ? 8 : 54;
  const widest = () => Math.max(1, Math.min(deepest(focus) - 2, 8));
  function fit() {
    // as many columns as sit comfortably on this screen
    let best = 1;
    for (split = 2; split <= widest(); split++) { if (render().width + margin() * 2 > scroll.clientWidth) break; best = split; }
    return best;
  }
  function show() {
    split = Math.max(1, Math.min(split || fit(), widest()));
    const { root, every, line, left, width } = render(), room = scroll.clientWidth, W = Math.max(room, Math.ceil(width + margin() * 2));
    place(root, (W - width) / 2 + left);
    every.forEach(n => { n.el.style.left = n.x + "px"; n.el.style.top = n.y + "px"; });
    const H = Math.ceil(Math.max(...every.map(n => n.y + n.h / 2)) + 34);
    box.style.width = W + "px"; box.style.height = H + "px";
    box.insertAdjacentHTML("afterbegin", `<svg width="${W}" height="${H}" aria-hidden="true">${threads(root)}</svg>`);
    years.textContent = "";
    const known = !small() && every.some(n => n.ids.some(id => people[id].b));
    let last = -99;
    for (let y = Math.ceil(line.first / 25) * 25; known && y <= line.last; y += 25) {
      const at = line.read(y); if (at === null || at - last < 60) continue;
      const s = document.createElement("span"); s.textContent = y; s.style.top = at + "px"; years.append(s); last = at;
    }
    linesOut.textContent = root.yarn.length; less.disabled = split <= 1; more.disabled = split >= widest();
    back.hidden = focus === home; back.textContent = "Back to " + (people[home].k || people[home].n);
    scroll.scrollLeft = root.x - room / 2;
  }
  function go(id) { location.hash = id === home ? "" : encodeURIComponent(id); }
  function follow(moved) {
    const id = decodeURIComponent(location.hash.slice(1));
    focus = people[id] ? id : home; split = 0; show();
    if (people[id]) document.querySelector(".treebox").scrollIntoView();
    if (moved) { const me = box.querySelector(".me a, .me .nm"); me.tabIndex = me.tabIndex < 0 ? -1 : 0; me.focus({ preventScroll: true }); }
  }
  less.addEventListener("click", () => { split--; show(); });
  more.addEventListener("click", () => { split++; show(); });
  back.addEventListener("click", () => go(home));
  window.addEventListener("hashchange", follow);
  let width = window.innerWidth, wait;
  window.addEventListener("resize", () => { if (window.innerWidth === width) return; width = window.innerWidth; clearTimeout(wait); wait = setTimeout(() => { split = 0; show(); }, 120); });
  document.querySelector(".ctl").hidden = false;
  document.fonts.ready.then(() => follow(false));
})();
