(function () {
"use strict";
var PEOPLE = {
  lexi: {n: "Lexi", r: "Literature", c: "#7c3aed"}, sage: {n: "Sage", r: "Domain expert", c: "#0e7490"},
  flint: {n: "Flint", r: "Critic", c: "#dc2626"}, tinker: {n: "Tinker", r: "Experiment designer", c: "#047857"},
  verity: {n: "Verity", r: "Fact-checker", c: "#b45309"}, orchestrator: {n: "Orchestrator", r: "Runs the session", c: "#111827"},
  quill: {n: "Quill", r: "Paper writer", c: "#1d4ed8"}, you: {n: "You", r: "", c: "#4f46e5"}, explainer: {n: "Explainer", r: "Easier versions", c: "#db2777"}
};
var STAGES = [["literature", "Literature"], ["takes", "Independent takes"], ["discussion", "Discussion"], ["checks", "Prior art & facts"], ["plan", "Benchmark plan"], ["call", "Your call"]];
var STAGE_NAME = {literature: "Literature review", takes: "Independent takes", discussion: "Discussion", checks: "Prior art and fact-check", plan: "Benchmark plan",
  approval: "Coding-agent prompt", code: "Experiment code", paper: "Paper draft", levels: "Easier versions", work: "Working"};
var PARTS = [["all", "The whole session", "literature, discussion, checks, a recommendation and a plan, for you to approve", "Whole session"],
  ["literature", "Just the literature map", "prior work as a connected map, with the published numbers to beat", "Literature map"],
  ["discuss", "Just the discussion", "independent takes, then a debate", "Discussion"],
  ["checks", "Just the checks", "prior art on the directions, and a fact-check", "Checks"],
  ["benchmark", "Just the benchmark plan", "the experiment, its conditions and the bars to clear", "Benchmark plan"]];
var SCOPE_STAGES = {literature: ["literature"], discuss: ["takes", "discussion"], checks: ["checks"], benchmark: ["plan", "call"]};
var state = {home: null, run: null, events: [], next: 0, live: "", meta: null, open: {}, sig: "", timer: null};
var $ = function (id) { return document.getElementById(id); };

function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]; }); }
function inl(s) { return esc(s).replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>').replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>"); }
function md(text) {
  var lines = String(text || "").split("\n"), out = [], list = null, table = [];
  function endList() { if (list) { out.push("</" + list + ">"); list = null; } }
  function endTable() {
    if (!table.length) return;
    var rows = table.filter(function (r) { return !/^\s*\|?[\s:|-]+\|?\s*$/.test(r); });
    out.push("<table>" + rows.map(function (r, i) {
      var cells = r.trim().replace(/^\||\|$/g, "").split("|").map(function (c) { return "<" + (i ? "td" : "th") + ">" + inl(c.trim()) + "</" + (i ? "td" : "th") + ">"; });
      return "<tr>" + cells.join("") + "</tr>"; }).join("") + "</table>");
    table = [];
  }
  lines.forEach(function (line) {
    var m;
    if (/^\s*\|.*\|\s*$/.test(line)) { endList(); table.push(line); return; }
    endTable();
    if ((m = line.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)/))) {
      var kind = /^\s*\d/.test(line) ? "ol" : "ul";
      if (list !== kind) { endList(); out.push("<" + kind + ">"); list = kind; }
      out.push("<li>" + inl(m[1]) + "</li>"); return;
    }
    endList();
    if ((m = line.match(/^#{1,4}\s+(.*)/))) out.push("<h4>" + inl(m[1]) + "</h4>");
    else if ((m = line.match(/^>\s?(.*)/))) out.push("<blockquote>" + inl(m[1]) + "</blockquote>");
    else if (/^-{3,}$/.test(line.trim())) out.push("<hr>");
    else if (line.trim()) out.push("<p>" + inl(line) + "</p>");
  });
  endList(); endTable();
  return out.join("");
}
function face(who, cls) {
  var key = PEOPLE[who] && who !== "explainer" ? who : "orchestrator";
  return '<svg class="face ' + (cls || "") + '" viewBox="0 0 64 64"><use href="/avatars.svg#av-' + key + '"/></svg>';
}
function api(path, body) {
  return fetch(path, body ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)} : {})
    .then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(j.error || r.statusText); return j; }); });
}
function ago(t) { var s = Math.max(0, Date.now() / 1000 - t); return s < 90 ? "just now" : s < 5400 ? Math.round(s / 60) + " min ago" : s < 129600 ? Math.round(s / 3600) + " h ago" : Math.round(s / 86400) + " d ago"; }

/* ---------------------------------------------------------------- side */
function side() {
  var h = state.home, out = '<a class="brand" href="#/">Quorum</a><button class="btn primary" style="width:100%" id="newq">+ New question</button>';
  if (!h) { $("side").innerHTML = out; bindSide(); return; }
  var live = h.runs.filter(function (r) { return r.status === "running"; });
  if (live.length) out += '<div class="proj">Working now</div>' + live.map(function (r) { return '<a class="item" href="#/run/' + r.id + '">' + esc(r.question.slice(0, 60)) + "<small>" + esc(r.project) + "</small></a>"; }).join("");
  h.projects.forEach(function (p) {
    out += '<div class="proj">' + esc(p.name) + "</div>";
    out += p.sessions.map(function (s) {
      var run = h.runs.filter(function (r) { return r.session === s.id; })[0];
      return '<a class="item" href="' + (run ? "#/run/" + run.id : "/s/" + encodeURIComponent(p.name) + "/" + s.id) + '">' + esc((s.question || "").slice(0, 70)) + "<small>" + esc(s.status) + " · " + ago(Date.parse(s.updated) / 1000) + "</small></a>";
    }).join("") || '<div class="muted" style="margin-left:10px">No sessions yet</div>';
  });
  $("side").innerHTML = out; bindSide();
}
function bindSide() { $("newq").onclick = function () { location.hash = "#/"; }; }

/* ---------------------------------------------------------------- new question */
function newQuestion() {
  stop(); var h = state.home || {projects: [], claude: {found: true}};
  var warn = h.claude.found ? "" : '<div class="err">Claude Code wasn\'t found on this Mac. Install it from https://claude.ai/install.sh, then restart Quorum.</div>';
  $("main").innerHTML = '<h1>What are you working on?</h1><p class="muted">A panel of Claude helpers will map prior work, debate it and bring you a recommendation to approve. Grab your coffee and watch them work.</p>' + warn +
    '<div class="card"><label class="f">Project</label><input type="text" id="proj" list="projs" placeholder="a short name, e.g. quantised_reasoning" value="' + esc((h.projects[0] || {}).name || "") + '"><datalist id="projs">' +
    h.projects.map(function (p) { return '<option value="' + esc(p.name) + '">'; }).join("") + '</datalist>' +
    '<div id="about" hidden><label class="f">What is this new project about?</label><textarea id="desc" placeholder="One or two sentences"></textarea></div>' +
    '<label class="f">What to run</label><div class="seg" id="parts">' + PARTS.map(function (x, i) { return '<label><input type="radio" name="part" value="' + x[0] + '"' + (i === 0 ? " checked" : "") + ">" + x[3] + "</label>"; }).join("") + '</div><p class="muted" id="partnote"></p>' +
    '<label class="f">Your question</label><textarea id="q" placeholder="e.g. What is the most valuable inference-time method for recovering reasoning fidelity in quantised LLMs?"></textarea>' +
    '<label class="f">Your notes (optional)</label><textarea id="notes" placeholder="Paste anything the panel should treat as given: constraints, results, what you already tried."></textarea>' +
    '<div class="row"><input type="file" id="nfile" accept=".md,.txt,text/*"><span class="muted">or load a notes file</span></div>' +
    '<label class="f">How well do you know this field?</label><div class="seg" id="lvl">' +
    [["newcomer", "New to it"], ["familiar", "Some background"], ["expert", "Expert"]].map(function (x, i) { return '<label><input type="radio" name="lv" value="' + x[0] + '"' + (i === 1 ? " checked" : "") + ">" + x[1] + "</label>"; }).join("") +
    '</div><div class="row"><button class="btn primary" id="go">Start</button><span class="muted">It uses your Claude plan. A round takes a few minutes.</span></div><div id="e"></div></div>';
  var names = h.projects.map(function (p) { return p.name; });
  function about() { $("about").hidden = !$("proj").value.trim() || names.indexOf($("proj").value.trim()) >= 0; }
  $("proj").oninput = about; about();
  function note() { var v = (document.querySelector("input[name=part]:checked") || {}).value, x = PARTS.filter(function (p) { return p[0] === v; })[0]; $("partnote").textContent = x ? x[1].replace("Just the ", "Only the ") + ": " + x[2] + "." : ""; }
  document.querySelectorAll("input[name=part]").forEach(function (r) { r.onchange = note; }); note();
  $("nfile").onchange = function () { var f = this.files[0]; if (!f) return; var r = new FileReader(); r.onload = function () { $("notes").value = r.result; }; r.readAsText(f); };
  $("go").onclick = function () {
    $("go").disabled = true; $("e").innerHTML = "";
    api("/api/start", {project: $("proj").value.trim(), description: $("desc").value, question: $("q").value, notes: $("notes").value,
      level: (document.querySelector("input[name=lv]:checked") || {}).value, stage: (document.querySelector("input[name=part]:checked") || {}).value}).then(function (r) { location.hash = "#/run/" + r.run; })
      .catch(function (e) { $("e").innerHTML = '<div class="err">' + esc(e.message) + "</div>"; $("go").disabled = false; });
  };
}

/* ---------------------------------------------------------------- run view */
function stop() { if (state.timer) clearTimeout(state.timer); state.timer = null; }
function openRun(id) {
  stop(); state.run = id; state.events = []; state.next = 0; state.live = ""; state.meta = null; state.sig = ""; state.open = {}; state.feedSig = ""; state.seen = 0; state.mapDone = false;
  $("main").innerHTML = '<div id="head"></div><div class="stages" id="stages"></div><div class="cast" id="cast"></div><div id="mapbox"></div><div id="feed"></div><div id="act"></div>';
  $("main").onclick = function (e) {
    var b = e.target.closest("[data-more]"); if (b) { state.open[b.getAttribute("data-more")] = !state.open[b.getAttribute("data-more")]; drawFeed(); }
  };
  poll();
}
function poll() {
  var id = state.run;
  api("/api/run/" + id + "?after=" + state.next).then(function (v) {
    if (id !== state.run) return;
    var wasRunning = state.meta && state.meta.status === "running"; state.wasRunning = wasRunning && v.meta.status !== "running";
    state.events = state.events.concat(v.events); state.next = v.next; state.live = v.live; state.meta = v.meta;
    if (wasRunning && v.meta.status !== "running") refreshHome();
    drawRun();
    state.timer = setTimeout(poll, v.meta.status === "running" ? 700 : 2500);
    if (v.meta.status === "running") refreshHome();
  }).catch(function (e) { $("main").innerHTML = '<div class="err">' + esc(e.message) + '</div><a href="#/">Back</a>'; });
}
function refreshHome() { api("/api/home").then(function (h) { state.home = h; side(); }); }

function derive() {
  var agents = {}, order = [], stageSeen = {}, say = [], last = "", act = {}, called = false, approved = false, resultsIn = false, paperDone = false;
  state.events.forEach(function (e, i) {
    if (e.k === "agent") {
      var a = agents[e.id] || (agents[e.id] = {id: e.id, who: e.who, task: e.task, stage: e.stage, state: "start", i: i});
      if (e.state === "done") { a.state = "done"; a.text = e.text; a.failed = e.failed; a.di = i; delete act[e.who]; }
      if (e.state === "start") { order.push(a); stageSeen[e.stage] = stageSeen[e.stage] || i; }
    } else if (e.k === "activity") act[e.who] = e.text || "";
    else if (e.k === "say") { say.push(e); last = e.text; }
    else if (e.k === "approved") approved = true;
    else if (e.k === "results_in") resultsIn = true;
    else if (e.k === "paper") paperDone = true;
  });
  return {agents: agents, order: order, stageSeen: stageSeen, say: say, last: last, act: act, approved: approved, resultsIn: resultsIn, paperDone: paperDone};
}
function stageState(d, key) {
  var meta = state.meta, running = meta.status === "running";
  if (key === "call") return d.approved ? "done" : (meta.waiting === "checkpoint" && !running ? "on" : "");
  var list = d.order.filter(function (a) { return a.stage === key; });
  if (!list.length) return "";
  var busy = list.some(function (a) { return a.state === "start"; });
  var later = STAGES.map(function (s) { return s[0]; }).slice(STAGES.map(function (s) { return s[0]; }).indexOf(key) + 1).some(function (k) { return d.stageSeen[k] != null; });
  return busy ? "on" : (later || !running || d.stageSeen.approval != null ? "done" : "on");
}
function drawRun() {
  var m = state.meta, d = derive(), running = m.status === "running";
  var pill = running ? '<span class="pill run">Working…</span>' : m.status === "error" ? '<span class="pill bad">Stopped</span>' : '<span class="pill wait">Waiting for you</span>';
  $("head").innerHTML = pill + " <span class='muted'>" + esc(m.project) + "</span><h1>" + esc(m.question === "(continuing)" ? "Continuing session " + m.session : m.question) + "</h1>" +
    '<div class="row">' + (m.session ? '<a class="btn" href="/s/' + encodeURIComponent(m.project) + "/" + m.session + '">Open the full session page</a>' : "") +
    (running ? '<button class="btn" id="cancel">Stop</button>' : "") + "</div>";
  if (running) $("cancel").onclick = function () { api("/api/cancel", {run: m.id}); };
  var scope = m.scope || "all", shown = STAGES.filter(function (s) { return scope === "all" || (SCOPE_STAGES[scope] || []).indexOf(s[0]) >= 0 || d.stageSeen[s[0]] != null; });
  var chips = shown.map(function (s) { return '<div class="stage ' + stageState(d, s[0]) + '">' + s[1] + "</div>"; });
  ["approval", "code", "paper"].forEach(function (k) { if (d.stageSeen[k] != null) chips.push('<div class="stage ' + (d.order.some(function (a) { return a.stage === k && a.state === "start"; }) ? "on" : "done") + '">' + STAGE_NAME[k] + "</div>"); });
  $("stages").innerHTML = chips.join("");
  var cast = (scope === "all" ? ["lexi", "sage", "flint", "tinker", "verity"] : ["lexi", "sage", "flint", "tinker", "verity"].filter(function (w) { return d.order.some(function (a) { return a.who === w; }); })).concat(d.order.some(function (a) { return a.who === "quill"; }) ? ["quill"] : [], ["orchestrator"]).map(function (w) {
    var mine = d.order.filter(function (a) { return a.who === w; }), working = mine.some(function (a) { return a.state === "start"; }), done = mine.length && !working;
    if (w === "orchestrator") { working = running && !d.order.some(function (a) { return a.state === "start"; }); done = !running; }
    var p = PEOPLE[w];
    return '<div class="member ' + (working ? "working" : done ? "done" : "") + '" style="--c:' + p.c + '"><div class="ring">' + face(w) + "</div><b>" + p.n + "</b></div>";
  });
  $("cast").innerHTML = cast.join("");
  drawMap();
  drawFeed(d);
  var sig = [m.status, m.waiting, d.approved, d.resultsIn, d.paperDone, state.events.filter(function (e) { return e.k === "error"; }).length].join("|");
  if (sig !== state.sig) { state.sig = sig; drawAct(d); }
}

function drawMap() {
  var ev = state.events.filter(function (e) { return e.k === "map"; })[0];
  state.hasMap = !!ev;
  if (!ev || state.mapDone) return;
  state.mapDone = true;
  $("mapbox").innerHTML = '<div class="divider">Literature map</div><p class="muted">' + ev.papers + " papers in " + ev.topics + " topics. Circles with ▾ open their description and papers; papers are links.</p>" + ev.html;
  wireMap($("mapbox").querySelector(".graph"));
}
function wireMap(g) {
  if (!g) return;
  var svg = g.querySelector("svg"), nodes = [].slice.call(g.querySelectorAll(".n")), lines = [].slice.call(g.querySelectorAll(".e")),
    pops = [].slice.call(g.querySelectorAll(".pop")), open = null, home = svg.getAttribute("viewBox"), drag = null, moved = false;
  function light(id) {
    g.classList.toggle("focus", !!id); var hot = {};
    if (id) { hot[id] = 1; lines.forEach(function (l) { var a = l.getAttribute("data-a"), b = l.getAttribute("data-b"); if ((a === id || b === id) && !(id !== "root" && l.classList.contains("trunk"))) { hot[a] = 1; hot[b] = 1; } }); }
    nodes.forEach(function (n) { n.classList.toggle("hot", !!hot[n.getAttribute("data-n")]); });
    lines.forEach(function (l) { var a = l.getAttribute("data-a"), b = l.getAttribute("data-b"); l.classList.toggle("hot", !!id && (a === id || b === id) && !!hot[a] && !!hot[b]); });
  }
  function show(id) { open = id; pops.forEach(function (p) { p.hidden = p.getAttribute("data-for") !== id; p.scrollTop = 0; }); nodes.forEach(function (n) { n.classList.toggle("on", n.getAttribute("data-n") === id); }); light(id); }
  nodes.forEach(function (n) {
    var id = n.getAttribute("data-n");
    n.addEventListener("mouseenter", function () { if (!open) light(id); });
    n.addEventListener("mouseleave", function () { if (!open) light(null); });
    if (n.getAttribute("role") === "button") {
      n.addEventListener("click", function () { if (!moved) show(open === id ? null : id); });
      n.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); show(open === id ? null : id); } });
    }
  });
  pops.forEach(function (p) { p.querySelector(".close").addEventListener("click", function () { show(null); }); });
  function box() { return svg.getAttribute("viewBox").split(" ").map(Number); }
  [].forEach.call(g.querySelectorAll("[data-zoom]"), function (b) {
    b.addEventListener("click", function () {
      var f = +b.getAttribute("data-zoom"); if (!f) { svg.setAttribute("viewBox", home); return; }
      var v = box(), w = v[2] * f, h = v[3] * f; svg.setAttribute("viewBox", [v[0] + (v[2] - w) / 2, v[1] + (v[3] - h) / 2, w, h].join(" "));
    });
  });
  svg.addEventListener("pointerdown", function (e) { moved = false; drag = {x: e.clientX, y: e.clientY, v: box()}; });
  addEventListener("pointermove", function (e) {
    if (!drag || !g.isConnected) return;
    var dx = e.clientX - drag.x, dy = e.clientY - drag.y; if (Math.abs(dx) + Math.abs(dy) > 4) moved = true; if (!moved) return;
    var r = svg.getBoundingClientRect(), k = Math.max(drag.v[2] / r.width, drag.v[3] / r.height);
    svg.setAttribute("viewBox", [drag.v[0] - dx * k, drag.v[1] - dy * k, drag.v[2], drag.v[3]].join(" "));
  });
  addEventListener("pointerup", function () { drag = null; });
  svg.addEventListener("click", function (e) { if (moved) { e.preventDefault(); return; } if (!e.target.closest(".n")) show(null); });
}

function sections(text) {
  var parts = {}, key = "", re = /^(POSITION|REASONING|CONFIDENCE|SOURCES|FROM YOUR NOTES|OPEN QUESTIONS|LANDSCAPE|WORKS|GAPS|CONFIRMED|FLAGGED|MAP|REPORTED NUMBERS)\s*:\s*/;
  String(text || "").split("\n").forEach(function (line) {
    var m = line.match(re); if (m) { key = m[1]; parts[key] = line.slice(m[0].length); } else if (key) parts[key] += "\n" + line; else parts._ = (parts._ || "") + line + "\n";
  });
  return parts;
}
function clip(key, html) {
  if (html.length < 700) return html;  // short enough to show whole
  var open = state.open[key];
  return '<div class="' + (open ? "open" : "") + '"><div class="clip">' + html + '</div><button class="more" data-more="' + key + '">' + (open ? "Show less" : "Show more") + "</button></div>";
}
function planHtml(text) {
  var j; try { j = JSON.parse(String(text).replace(/^```(?:json)?|```$/gm, "").trim()); } catch (e) { return md(text); }
  var h = j.applicable === false ? "<p><b>No benchmark applies.</b> " + esc(j.why_not || "") + "</p>" : "<p><b>" + esc(j.objective || "") + "</b></p>";
  function table(items, cols) { return items && items.length ? "<table><tr>" + cols.map(function (c) { return "<th>" + c[1] + "</th>"; }).join("") + "</tr>" + items.map(function (x) { return "<tr>" + cols.map(function (c) { return "<td>" + esc(x[c[0]] || "") + "</td>"; }).join("") + "</tr>"; }).join("") + "</table>" : ""; }
  h += "<h4>Conditions</h4>" + table(j.conditions, [["name", "Name"], ["role", "Role"], ["description", "What it is"]]);
  h += "<h4>Benchmarks</h4>" + table(j.benchmarks, [["name", "Name"], ["metric", "Metric"], ["dataset", "Dataset"]]);
  if (j.success_criteria && j.success_criteria.length) h += "<h4>If…</h4><ul>" + j.success_criteria.map(function (c) { return "<li><b>" + esc(c.outcome) + ":</b> " + esc(c.criterion) + "</li>"; }).join("") + "</ul>";
  return h;
}
function verdictPill(v) {
  var t = String(v || "").trim(), k = /^novel/i.test(t) ? "good" : /covered/i.test(t) ? "bad" : "wait";
  return '<span class="pill ' + k + '">' + esc(t || "?") + "</span>";
}
function priorArtHtml(text) {
  var items = [], cur = null, re = /^(IDEA|CLOSEST PRIOR WORK|LINK|ALREADY DOES|DIFFERENT|VERDICT)\s*:\s*(.*)$/i, key = "";
  String(text || "").split("\n").forEach(function (line) {
    var m = line.replace(/^[-*\s]+/, "").replace(/\*\*/g, "").match(re);
    if (m) { key = m[1].toUpperCase(); if (key === "IDEA") { cur = {}; items.push(cur); } if (cur) cur[key] = m[2]; }
    else if (cur && key && line.trim()) cur[key] += " " + line.trim();
  });
  if (!items.length) return md(text);
  function work(x) {
    var L = String(x.LINK || ""), ax = L.match(/arXiv:\s*(\d{4}\.\d{4,5})/i), dx = L.match(/\b(10\.\d{4,}\/[^\s)>\],;]+)/),
      url = ax ? "https://arxiv.org/abs/" + ax[1] : dx ? "https://doi.org/" + dx[1] : (L.match(/https?:\/\/[^\s)>\]]+/) || [])[0], w = esc(x["CLOSEST PRIOR WORK"] || "none found");
    return url ? '<a href="' + esc(url) + '" target="_blank" rel="noopener">' + w + "</a>" : w;
  }
  return '<p class="muted">Lexi searched the literature for each direction the group proposed, to show what is new and what is already done.</p><div class="scroll"><table><tr><th>Direction</th><th>Closest prior work</th><th>Already does</th><th>What is different</th><th>Verdict</th></tr>' +
    items.map(function (x) { return "<tr><td><b>" + esc(x.IDEA || "") + "</b></td><td>" + work(x) + "</td><td>" + esc(x["ALREADY DOES"] || "") + "</td><td>" + esc(x.DIFFERENT || "") + "</td><td>" + verdictPill(x.VERDICT) + "</td></tr>"; }).join("") + "</table></div>";
}
function factHtml(text) {
  var s = sections(text);
  function col(label, cls, body) { return '<div><span class="pill ' + cls + '">' + label + "</span>" + (body && body.trim() && !/^none\b/i.test(body.trim()) ? md(body) : '<p class="muted">Nothing.</p>') + "</div>"; }
  if (!s.CONFIRMED && !s.FLAGGED) return md(text);
  return '<div class="two">' + col("Confirmed", "good", s.CONFIRMED) + col("Flagged", "bad", s.FLAGGED) + "</div>";
}
function glanceHtml(d) {
  var rows = d.order.filter(function (a) { return a.stage === "takes" && a.state === "done" && !a.failed; }).map(function (a) {
    var s = sections(a.text), p = PEOPLE[a.who] || PEOPLE.orchestrator;
    return '<tr><td><b style="color:' + p.c + '">' + p.n + "</b></td><td>" + inl(String(s.POSITION || s._ || "").trim().split("\n")[0]) + "</td><td>" + esc(String(s.CONFIDENCE || "").trim().split("\n")[0]) + "</td></tr>";
  });
  return rows.length ? '<article class="card"><b>Where they stand before the discussion</b><div class="scroll"><table><tr><th>Who</th><th>Position</th><th>Confidence</th></tr>' + rows.join("") + "</table></div></article>" : "";
}

function paperCard(e, i) {
  var names = {abstract: "Abstract", introduction: "Introduction", related_work: "Related work", method: "Method", experiments: "Experimental setup", results: "Results", discussion: "Discussion", limitations: "Limitations", conclusion: "Conclusion"};
  var order = ["abstract", "introduction", "related_work", "method", "experiments", "results", "discussion", "limitations", "conclusion"], sec = e.sections || {};
  var m = state.meta, href = "/p/" + encodeURIComponent(m.project) + "/" + encodeURIComponent(m.session) + "/paper.zip";
  return '<div class="divider">Paper draft</div>' + card("quill", "p" + i, "Draft " + (e.version || 1) + " · written from your results", "<p style=\"font-size:16px;font-weight:600\">" + esc(e.title || "Untitled") + "</p>" +
    (sec.abstract ? "<p>" + inl(sec.abstract) + "</p>" : "") +
    (e.problems && e.problems.length ? '<div class="err"><b>Fix before sharing</b><ul>' + e.problems.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul></div>" : '<p class="muted">✓ Every citation is a verified paper and every decimal number is traceable to your results.</p>') +
    order.filter(function (k) { return k !== "abstract" && sec[k]; }).map(function (k) { return "<details><summary>" + names[k] + "</summary>" + md(sec[k]) + "</details>"; }).join("") +
    '<div class="row"><a class="btn primary" href="' + href + '">Download LaTeX project (.zip)</a><span class="muted">Open it in any LaTeX editor. Not compiled here.</span></div>', false);
}

function card(who, key, label, html, fresh) {
  var p = PEOPLE[who] || PEOPLE.orchestrator;
  return '<article class="card take' + (fresh ? " fresh" : "") + '" style="--c:' + p.c + '"><div class="who">' + face(who) + '<div><div class="name">' + p.n + '</div><div class="muted">' + label + "</div></div></div>" + html + "</article>";
}
function drawFeed(d) {
  d = d || derive();
  var sig = [state.next, state.meta.status, JSON.stringify(state.open)].join("|");
  if (sig === state.feedSig) return;  // nothing new: leave the page alone so it doesn't flicker
  state.feedSig = sig;
  var out = "", lastStage = "", turn = 0, n = 0, seen = state.seen || 0;
  state.events.forEach(function (e, i) {
    if (e.k === "results_in") { out += '<div class="divider">Results</div><article class="card"><b>Results checked against the plan</b><p class="muted">' + esc(e.coverage) + "</p>" + (e.readings ? clip("r" + i, md(e.readings)) : "") + "</article>"; lastStage = ""; return; }
    if (e.k === "paper") { out += paperCard(e, i); return; }
    if (e.k === "error") { out += '<div class="err">' + esc(e.text) + "</div>"; return; }
    if (e.k === "code") { out += '<article class="card"><b>Experiment code saved</b><p class="muted">' + esc(e.folder) + "</p><p>" + (e.files || []).map(function (f) { return "<code>" + esc(f) + "</code>"; }).join(" ") + "</p>" + ((e.run || []).length ? "<p>Run: " + e.run.map(function (r) { return "<code>" + esc(r) + "</code>"; }).join(" then ") + "</p>" : "") + ((e.warnings || []).length ? '<p class="muted">' + e.warnings.map(esc).join("; ") + "</p>" : "") + "</article>"; return; }
    if (e.k !== "agent" || e.state !== "done") {
      if (e.k === "agent" && e.stage !== lastStage && e.stage !== "work" && !(e.stage === "literature" && state.hasMap)) { lastStage = e.stage; out += (e.stage === "discussion" ? glanceHtml(d) : "") + '<div class="divider">' + (STAGE_NAME[e.stage] || e.stage) + "</div>"; }
      return;
    }
    var a = d.agents[e.id], p = PEOPLE[a.who] || PEOPLE.orchestrator, s = sections(a.text), key = "a" + e.id, fresh = i >= seen;
    if (a.failed) { out += '<div class="err">' + p.n + " could not finish: " + esc(String(a.text).slice(0, 300)) + "</div>"; return; }
    if (a.stage === "takes") {
      out += card(a.who, key, p.r + " · individual take", '<p style="font-size:16px;font-weight:600">' + inl(s.POSITION || s._ || a.text) + "</p>" + (s.CONFIDENCE ? '<span class="pill">' + esc(s.CONFIDENCE.trim()) + " confidence</span>" : "") + (s.REASONING ? clip(key, md(s.REASONING)) : ""), fresh);
    } else if (a.stage === "discussion") {
      n++; out += '<div class="msg ' + (n % 2 ? "" : "r") + '" style="--c:' + p.c + '">' + face(a.who) + '<div class="bubble' + (fresh ? " fresh" : "") + '"><span class="name">' + p.n + "</span>" + md(a.text) + "</div></div>";
    } else if (a.stage === "literature") {
      if (state.hasMap) return;  // the map above is the review
      out += card(a.who, key, "Literature review", md(s.LANDSCAPE || a.text) + (s.GAPS ? "<h4>Gaps</h4>" + clip(key, md(s.GAPS)) : "") + (s.WORKS ? '<p class="muted">' + s.WORKS.split("\n").filter(function (x) { return x.trim(); }).length + " papers listed</p>" : ""), fresh);
    } else if (a.stage === "checks" && a.who === "lexi") {
      out += card(a.who, key, "Prior art · literature on the directions proposed", priorArtHtml(a.text), fresh);
    } else if (a.stage === "checks") {
      out += card(a.who, key, "Fact-check", factHtml(a.text), fresh);
    } else if (a.stage === "paper") {
      return;  // the saved draft below is what to read
    } else if (a.stage === "plan") {
      out += card(a.who, key, "Benchmark plan", clip(key, planHtml(a.text)), fresh);
    } else if (a.stage === "levels") {
      return;
    } else {
      out += card(a.who, key, STAGE_NAME[a.stage] || "Result", clip(key, md(a.text)), fresh);
    }
  });
  var m = state.meta;
  d.order.filter(function (a) { return a.state === "start"; }).forEach(function (a) {
    var p = PEOPLE[a.who] || PEOPLE.orchestrator;
    out += '<div class="typing">' + face(a.who, "s") + "<span><b style='color:" + p.c + "'>" + p.n + "</b> " + "is working on it" + ' <span class="dots"><i></i><i></i><i></i></span></span></div>';
  });
  if (m.status === "running" && !d.order.some(function (a) { return a.state === "start"; })) out += '<div class="typing">' + face("orchestrator", "s") + '<span><b>Orchestrator</b> is putting it together <span class="dots"><i></i><i></i><i></i></span></span></div>';
  state.seen = state.next;
  var screen = document.scrollingElement, follow = screen.scrollHeight - screen.scrollTop - innerHeight < 160;
  $("feed").innerHTML = out;
  if (follow && m.status === "running") screen.scrollTop = screen.scrollHeight;  // keep up with the latest, unless you scrolled away
}

function drawAct(d) {
  var m = state.meta, box = $("act"), h = "", canResults = d.approved || d.resultsIn || d.stageSeen.code != null;
  if (m.status === "running") { box.innerHTML = '<div class="act-panel idle"><b>Your answer bar</b><p class="muted">It appears here when the panel has its recommendation: approve it, adopt one persona\'s view, or send it back with guidance. Nothing is approved until you press the button.</p></div>'; return; }
  var last = d.last ? '<div class="body">' + md(d.last) + "</div>" : "";
  if (m.status === "error") {
    h = '<div class="act-panel"><b>Something stopped this run.</b><p class="muted">Your work so far is saved. You can send a message to carry on.</p>' + replyBox("Send") + "</div>";
  } else if (m.waiting === "part_done") {
    var scope = m.scope || "all", left = PARTS.filter(function (x) { return x[0] !== "all" && x[0] !== scope; });
    h = '<div class="act-panel"><h2 style="margin-top:0">Done: ' + esc((PARTS.filter(function (x) { return x[0] === scope; })[0] || ["", "this part"])[1].toLowerCase()) + "</h2>" + last +
      (m.session ? '<p><a class="btn" href="/s/' + encodeURIComponent(m.project) + "/" + m.session + '">Open the full session page</a></p>' : "") +
      '<label class="f">Add another part to this session</label><div class="row">' + left.map(function (x) { return '<button class="btn" data-part="' + x[0] + '">' + x[1].replace("Just the ", "Add the ") + "</button>"; }).join("") + "</div>" +
      '<label class="f">Or send this part back with your comments</label><textarea id="reply" placeholder="What should change? The panel redoes this part with your guidance."></textarea><div class="row"><button class="btn primary" id="redo">Send back</button></div>' +
      (canResults || scope === "benchmark" ? resultsBox(false) : "") +
      '<p class="muted">Nothing here needs approving. Every part you add keeps what is already saved.</p><div id="e"></div></div>';
  } else if (m.waiting === "paper") {
    h = '<div class="act-panel"><h2 style="margin-top:0">Your paper draft</h2>' + last +
      '<label class="f">Ask Quill for changes</label><textarea id="reply" placeholder="For example: shorten the introduction, aim at a workshop paper, state the limitation about sample size"></textarea><div class="row"><button class="btn primary" id="revise">Revise the draft</button></div>' + (canResults ? resultsBox(false) : "") + '<div id="e"></div></div>';
  } else if (m.waiting === "checkpoint") {
    var after = d.resultsIn ? '<div class="row"><button class="btn" id="newdir">Send back: propose a new direction</button>' + (d.paperDone ? "" : '<button class="btn" id="paperbtn">Write the paper from these results</button>') + '<span class="muted">The results stay in the panel\'s context.</span></div>' : "";
    h = '<div class="act-panel"><h2 style="margin-top:0">' + (d.resultsIn ? "Your call on the results" : "Your call") + "</h2>" + last + after +
      '<div class="row"><button class="btn green" id="approve">Approve this recommendation</button><select id="persona"><option value="">Adopt one persona\'s view instead…</option>' +
      ["Sage", "Flint", "Tinker", "Lexi"].map(function (n) { return "<option>" + n + "</option>"; }).join("") + '</select><button class="btn" id="approveP" disabled>Approve that</button></div>' +
      '<label class="f">Or send it back with your guidance</label><div class="chips row">' + ["@Sage", "@Flint", "@Tinker", "@Lexi"].map(function (n) { return '<button data-at="' + n + '">' + n + "</button>"; }).join("") +
      '<span class="muted">name who should redo their take; leave empty for everyone</span></div><textarea id="reply" placeholder="What should change?"></textarea><div class="row"><button class="btn primary" id="send">Send back</button></div>' + (canResults ? resultsBox(false) : "") + '<div id="e"></div></div>';
  } else if (m.waiting === "code_questions") {
    h = '<div class="act-panel"><h2 style="margin-top:0">Before Tinker writes the code</h2>' + last +
      '<label class="f">Format</label><div class="seg"><label><input type="radio" name="fmt" value="a Python script" checked>Python script</label><label><input type="radio" name="fmt" value="a Jupyter notebook (.ipynb)">Jupyter notebook</label></div>' +
      '<label class="f">Compute you have</label><textarea id="comp" placeholder="Where it runs (laptop, Colab, cloud, cluster), GPU and memory, how many, and how many hours you can spend"></textarea>' +
      '<label class="f">Already set up (optional)</label><textarea id="have" placeholder="Model weights, libraries or datasets to use; anything not to download"></textarea><div class="row"><button class="btn primary" id="codego">Write the code</button></div><div id="e"></div></div>';
  } else if (m.waiting === "results") {
    h = '<div class="act-panel"><h2 style="margin-top:0">Run it, then bring the results back</h2>' + last +
      '<p class="muted">Run the smoke test first. When the experiment finishes, choose <code>results/results.json</code>.</p>' + resultsBox(true) + '<div id="e"></div></div>';
  } else {
    h = '<div class="act-panel">' + last + replyBox("Send") + "</div>";
  }
  box.innerHTML = h; bindAct(d);
  if (state.wasRunning) box.scrollIntoView({behavior: "smooth", block: "start"});  // it just became your turn
}
function resultsBox(open) {
  return '<details class="rbox"' + (open ? " open" : "") + '><summary>Bring results back</summary><label class="f">Notes on this run (optional)</label>' +
    '<textarea id="rnote" placeholder="Anything the panel should know: a crashed seed, a changed setting, what looked odd. They are treated as your own account."></textarea>' +
    '<div class="row"><input type="file" id="rfile" accept=".json,application/json"><button class="btn primary" id="rsend" disabled>Check the results</button></div></details>';
}
function replyBox(label) { return '<textarea id="reply" placeholder="Type your reply"></textarea><div class="row"><button class="btn primary" id="send">' + label + '</button></div><div id="e"></div>'; }
function say(text, btn) {
  if (btn) btn.disabled = true;
  api("/api/reply", {run: state.run, text: text}).then(function () { state.sig = ""; poll(); }).catch(function (e) { $("e").innerHTML = '<div class="err">' + esc(e.message) + "</div>"; if (btn) btn.disabled = false; });
}
function bindAct() {
  var a = $("approve"), s = $("send"), pe = $("persona");
  if (a) a.onclick = function () { say("approve", a); };
  if (pe) { pe.onchange = function () { $("approveP").disabled = !pe.value; }; $("approveP").onclick = function () { say("approve " + pe.value, $("approveP")); }; }
  document.querySelectorAll("[data-at]").forEach(function (b) { b.onclick = function () { var t = $("reply"); t.value = (b.getAttribute("data-at") + " " + t.value).replace(/\s+$/, " "); t.focus(); }; });
  if (s) s.onclick = function () { var t = $("reply").value.trim(); if (!t) { $("e").innerHTML = '<div class="err">Type something first.</div>'; return; } say(t, s); };
  function ask(text, btn) { btn.disabled = true; api("/api/paper", {run: state.run, text: text}).then(function () { state.sig = ""; poll(); }).catch(function (e) { $("e").innerHTML = '<div class="err">' + esc(e.message) + "</div>"; btn.disabled = false; }); }
  document.querySelectorAll("[data-part]").forEach(function (b) { b.onclick = function () { b.disabled = true; api("/api/stage", {run: state.run, part: b.getAttribute("data-part")}).then(function () { state.sig = ""; poll(); }).catch(function (e) { $("e").innerHTML = '<div class="err">' + esc(e.message) + "</div>"; b.disabled = false; }); }; });
  var rd = $("redo");
  if (rd) rd.onclick = function () { var t = $("reply").value.trim(); if (!t) { $("e").innerHTML = '<div class="err">Say what should change.</div>'; return; } rd.disabled = true; api("/api/stage", {run: state.run, part: state.meta.scope, text: t}).then(function () { state.sig = ""; poll(); }).catch(function (e) { $("e").innerHTML = '<div class="err">' + esc(e.message) + "</div>"; rd.disabled = false; }); };
  var nd = $("newdir"), pb = $("paperbtn"), rv = $("revise");
  if (nd) nd.onclick = function () { var t = $("reply"); t.value = "The hypothesis did not hold as stated. Say what the data does and does not rule out, then propose up to three new directions the numbers point to."; t.focus(); };
  if (pb) pb.onclick = function () { ask("", pb); };
  if (rv) rv.onclick = function () { var t = $("reply").value.trim(); if (!t) { $("e").innerHTML = '<div class="err">Say what to change.</div>'; return; } ask(t, rv); };
  var c = $("codego");
  if (c) c.onclick = function () {
    var comp = $("comp").value.trim(); if (!comp) { $("e").innerHTML = '<div class="err">Say what compute you have, so the code fits it.</div>'; return; }
    say("Format: " + document.querySelector("input[name=fmt]:checked").value + ". Compute: " + comp + ". Already set up: " + ($("have").value.trim() || "nothing in particular") + ".", c);
  };
  var rf = $("rfile"), rs = $("rsend"), body = "";
  if (rf) { rf.onchange = function () { var f = rf.files[0]; if (!f) return; var r = new FileReader(); r.onload = function () { body = r.result; rs.disabled = false; rs.setAttribute("data-name", f.name); }; r.readAsText(f); }; }
  if (rs) rs.onclick = function () { rs.disabled = true; api("/api/results", {run: state.run, filename: rs.getAttribute("data-name"), text: body, note: ($("rnote") || {}).value || ""}).then(function () { state.sig = ""; poll(); }).catch(function (e) { $("e").innerHTML = '<div class="err">' + esc(e.message) + "</div>"; rs.disabled = false; }); };
}

/* ---------------------------------------------------------------- routing */
function route() {
  var m = location.hash.match(/^#\/run\/([a-f0-9]+)/);
  if (m) openRun(m[1]); else newQuestion();
}
window.addEventListener("hashchange", route);
api("/api/home").then(function (h) { state.home = h; side(); route(); }).catch(function (e) { document.body.innerHTML = '<div class="err" style="margin:30px">' + esc(e.message) + "</div>"; });
})();
