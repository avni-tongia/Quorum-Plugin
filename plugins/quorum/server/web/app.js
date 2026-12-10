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
var state = {home: null, run: null, events: [], next: 0, meta: null, open: {}, closed: {}, toc: [], sig: "", timer: null, draft: blankDraft()};
function blankDraft() { return {q: "", notes: "", name: "", desc: "", project: null, part: "all", level: ""}; }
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
var ICON = {
  plus: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 3v10M3 8h10"/></svg>',
  edit: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M10.5 2.5l3 3L6 13H3v-3z"/></svg>',
  del: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 4.5h10M6.5 4.5V3h3v1.5M4.5 4.5l.7 8.5h5.6l.7-8.5"/></svg>'
};
function acts(list, label) {
  return '<span class="acts">' + list.map(function (a) {
    var t = {newin: "New question in " + label, rename: "Rename " + label, del: "Delete " + label}[a];
    return '<button type="button" data-act="' + a + '" title="' + esc(t) + '" aria-label="' + esc(t) + '">' + ICON[{newin: "plus", rename: "edit", del: "del"}[a]] + "</button>";
  }).join("") + "</span>";
}
function side() {
  if (state.editing) return;  // don't redraw under someone typing a new name
  var h = state.home, out = '<div class="top"><a class="brand" href="#/">Quorum</a><button type="button" class="btn mini" id="newp" title="Start a new project">' + ICON.plus + "Project</button></div>" +
    '<button class="btn primary" style="width:100%" id="newq">+ New question</button>';
  if (state.toc.length) out += '<div class="proj">In this report</div>' + state.toc.map(function (x) { return '<button class="item" data-go="' + x[0] + '">' + x[1] + "</button>"; }).join("");
  if (!h) { $("side").innerHTML = out; bindSide(); return; }
  function row(attrs, href, title, full, sub, on) {
    return '<div class="row' + (on ? " on" : "") + '"' + attrs + '><a class="item" href="' + href + '" title="' + esc(full) + '"><span class="t">' + esc(title) + "</span><small>" + sub + "</small></a>" + acts(["rename", "del"], "“" + title + "”") + "</div>";
  }
  var live = h.runs.filter(function (r) { return r.status === "running"; });
  if (live.length) out += '<div class="proj"><span class="pname">Working now</span></div>' + live.map(function (r) {
    return row(' data-p="' + esc(r.project) + '" data-s="' + esc(r.session || "") + '" data-r="' + r.id + '"', "#/run/" + r.id, r.title, r.question, esc(r.project), r.id === state.run);
  }).join("");
  h.projects.forEach(function (p) {
    out += '<div class="proj" data-p="' + esc(p.name) + '"><span class="pname">' + esc(p.name) + "</span>" + acts(["newin", "rename", "del"], p.name) + "</div>";
    out += p.sessions.map(function (s) {
      var run = h.runs.filter(function (r) { return r.session === s.id; })[0];
      return row(' data-p="' + esc(p.name) + '" data-s="' + s.id + '"' + (run ? ' data-r="' + run.id + '"' : ""), run ? "#/run/" + run.id : "/s/" + encodeURIComponent(p.name) + "/" + s.id,
        s.title, s.question, esc(s.status) + " · " + ago(Date.parse(s.updated) / 1000), run && run.id === state.run);
    }).join("") || '<div class="muted" style="margin-left:10px">No questions yet</div>';
  });
  $("side").innerHTML = out; bindSide();
  if (h.titling && !state.titleTimer) state.titleTimer = setTimeout(function () { state.titleTimer = null; refreshHome(); }, 4000);
}
function goNew(project) {
  state.draft = blankDraft(); state.draft.project = project;
  if (location.hash === "#/") route(); else location.hash = "#/";
}
function bindSide() {
  $("newq").onclick = function () { if (location.hash === "#/") route(); else location.hash = "#/"; };
  $("newp").onclick = function () { goNew(""); setTimeout(function () { var n = $("pname"); if (n) n.focus(); }, 0); };
  document.querySelectorAll("[data-go]").forEach(function (b) { b.onclick = function () { show(b.getAttribute("data-go")); }; });
  document.querySelectorAll("#side [data-act]").forEach(function (b) {
    b.onclick = function (e) {
      e.preventDefault(); e.stopPropagation();
      var box = b.closest("[data-p]"), isProj = box.classList.contains("proj"), act = b.getAttribute("data-act");
      var who = {project: box.getAttribute("data-p"), session: box.getAttribute("data-s") || "", run: box.getAttribute("data-r") || ""};
      if (isProj) who = {project: who.project};
      if (act === "newin") return goNew(who.project);
      if (act === "rename") return renameIn(box, who, isProj);
      var name = box.querySelector(isProj ? ".pname" : ".t").textContent;
      var msg = isProj ? "Delete the project “" + name + "” and all its questions?" : "Delete “" + name + "”?";
      if (!confirm(msg + "\n\nIt moves to the .trash folder in your Quorum data (~/QuorumResearch/.trash), where you can get it back.")) return;
      api("/api/delete", who).then(function () {
        var gone = isProj ? state.meta && state.meta.project === who.project : who.run && who.run === state.run;
        if (gone) location.hash = "#/";
        refreshHome();
      }).catch(function (err) { alert(err.message); });
    };
  });
}
function renameIn(box, who, isProj) {
  var label = box.querySelector(isProj ? ".pname" : ".t"), old = label.textContent, done = false;
  state.editing = true; box.classList.add("editing");
  label.innerHTML = '<input type="text" class="rename" maxlength="' + (isProj ? 40 : 80) + '" aria-label="New name">';
  var input = label.querySelector("input"); input.value = old; input.focus(); input.select();
  input.onclick = function (e) { e.preventDefault(); e.stopPropagation(); };
  if (isProj) input.oninput = function () { this.value = this.value.replace(/\s+/g, "_").replace(/[^A-Za-z0-9_-]/g, ""); };
  function finish(save) {
    if (done) return; done = true;
    var name = input.value.trim();
    if (!save || !name || name === old) { state.editing = false; return side(); }
    api("/api/rename", Object.assign({name: name}, who)).then(function () {
      state.editing = false;
      if (isProj && state.meta && state.meta.project === who.project) state.meta.project = name;
      refreshHome();
    }).catch(function (err) { state.editing = false; alert(err.message); side(); });
  }
  input.onkeydown = function (e) { if (e.key === "Enter") { e.preventDefault(); finish(true); } if (e.key === "Escape") finish(false); };
  input.onblur = function () { finish(true); };
}
function show(id) { var el = $(id); if (el) { el.open = true; el.scrollIntoView({behavior: "smooth", block: "start"}); } }
function toc() {
  var list = !state.meta || state.meta.status === "running" ? [] : [].map.call(document.querySelectorAll("#main details.sec"), function (d) { return [d.id, d.getAttribute("data-t")]; });
  if (JSON.stringify(list) !== JSON.stringify(state.toc)) { state.toc = list; side(); }
}
function sec(key, title, html) {
  return '<details class="sec" id="s-' + key + '" data-t="' + title + '"' + (state.closed["s-" + key] ? "" : " open") + "><summary><h2>" + title + "</h2></summary>" + html + "</details>";
}
document.addEventListener("toggle", function (e) { if (e.target.classList.contains("sec")) state.closed[e.target.id] = !e.target.open; }, true);

/* ---------------------------------------------------------------- new question */
var EXAMPLES = [["Quantised reasoning", "Which inference-time method best recovers reasoning accuracy in quantised LLMs?"],
  ["Varied question generation", "How can an LLM keep generating physics questions that are genuinely different from each other?"],
  ["Long context or retrieval", "When does retrieval beat a long context window for answering questions over large codebases?"]];
var LEVELS = [["newcomer", "New to it", "Plain words, every term explained"], ["familiar", "Some background", "Field-specific ideas explained"], ["expert", "Expert", "Concise, in the field's own terms"]];
var GO = {all: "Start the session", literature: "Map the literature", discuss: "Start the discussion", checks: "Run the checks", benchmark: "Plan the benchmark"};
var HOW = [["Map and debate", "Prior work, independent takes, then they argue"], ["You decide", "Approve the recommendation or send it back"], ["Experiment together", "They write the code, you run it and bring results back"], ["Write it up", "When you ask, a paper drafted from your results"]];

function choice(name, value, title, note, on, tag) {
  return '<label class="opt"><input type="radio" name="' + name + '" value="' + esc(value) + '"' + (on ? " checked" : "") + "><span><b>" + esc(title) +
    (tag ? "<em>" + tag + "</em>" : "") + "</b>" + (note ? "<small>" + esc(note) + "</small>" : "") + "</span></label>";
}
function picked(name) { var el = document.querySelector("input[name=" + name + "]:checked"); return el ? el.value : ""; }

function newQuestion() {
  stop(); var h = state.home || {projects: [], runs: [], claude: {found: true}};
  state.run = null; state.meta = null; toc();
  var draft = state.draft, names = h.projects.map(function (p) { return p.name; }), recent = ((h.runs || [])[0] || {}).project;
  var project = draft.project != null ? draft.project : names.indexOf(recent) >= 0 ? recent : names[0] || "";  // "" is a new project
  function levelOf(name) { return (h.projects.filter(function (p) { return p.name === name; })[0] || {}).level || "familiar"; }
  var cast = ["lexi", "sage", "flint", "tinker", "verity", "quill"].map(function (w) {
    return '<li style="--c:' + PEOPLE[w].c + '">' + face(w) + "<b>" + PEOPLE[w].n + "</b><small>" + PEOPLE[w].r + (w === "quill" ? "<br>after results" : "") + "</small></li>";
  }).join("");
  $("main").innerHTML = '<div class="intake">' +
    '<header class="hello"><ul class="panel" aria-label="Your panel">' + cast + "</ul><h1>What are you working on?</h1>" +
    "<p>Ask a research question. Your panel maps the prior work, argues it out and brings you a recommendation. " +
    "Then you work on it together: they plan and code the experiment, you run it, you go back and forth on the results, and Quill drafts your paper the way you want it. <b>You make every call.</b></p></header>" +
    (h.claude.found ? "" : '<div class="err">Claude Code wasn\'t found on this Mac. Install it from https://claude.ai/install.sh, then restart Quorum.</div>') +
    '<div class="ask"><label class="vh" for="q">Your research question</label><textarea id="q" rows="3" placeholder="Ask your research question…">' + esc(draft.q) + "</textarea>" +
    '<div class="try"><span>Try</span>' + EXAMPLES.map(function (x, i) { return '<button type="button" data-ex="' + i + '">' + x[0] + "</button>"; }).join("") + "</div></div>" +

    '<fieldset><legend>Project</legend><p class="muted">Sessions in one project build on each other.</p><div class="pills">' +
    names.map(function (n) { return choice("proj", n, n, "", n === project); }).join("") + choice("proj", "", "+ New project", "", !project) + "</div>" +
    '<div id="about" class="newproj"><div><label class="f" for="pname">Project name</label><input type="text" id="pname" maxlength="40" placeholder="e.g. quantised_reasoning" value="' + esc(draft.name) + '"></div>' +
    '<div><label class="f" for="desc">What is it about?</label><input type="text" id="desc" placeholder="One sentence" value="' + esc(draft.desc) + '"></div></div></fieldset>' +

    '<fieldset><legend>How far should the panel go?</legend><div class="choices parts">' +
    PARTS.map(function (x) { return choice("part", x[0], x[3], x[2].charAt(0).toUpperCase() + x[2].slice(1), x[0] === draft.part, x[0] === "all" ? "Recommended" : ""); }).join("") + "</div></fieldset>" +

    '<fieldset><legend>How well do you know this field?</legend><div class="choices levels">' +
    LEVELS.map(function (x) { return choice("lv", x[0], x[1], x[2], x[0] === (draft.level || levelOf(project))); }).join("") + "</div></fieldset>" +

    '<details class="notesbox"' + (draft.notes ? " open" : "") + "><summary>Add notes or constraints <span>optional</span></summary>" +
    '<label class="vh" for="notes">Your notes</label><textarea id="notes" placeholder="Anything the panel should treat as given: constraints, results, what you already tried.">' + esc(draft.notes) + "</textarea>" +
    '<label class="drop" id="drop"><input type="file" id="nfile" class="vh" accept=".md,.txt,text/*"><span id="dropnote">Drop a .md or .txt file here, or <u>browse</u></span></label></details>' +

    '<div id="e" role="alert"></div><div class="gobar"><button class="btn primary" id="go"></button><span id="hint" class="muted" aria-live="polite"></span></div>' +
    '<ol class="how" aria-label="What happens next">' + HOW.map(function (x) { return "<li><b>" + x[0] + "</b><small>" + x[1] + "</small></li>"; }).join("") + "</ol></div>";

  var busy = false;
  function missing() {
    if (!$("q").value.trim()) return "Type your question to begin.";
    if (!picked("proj") && !$("pname").value) return "Name your new project.";
    if (!picked("proj") && names.indexOf($("pname").value) < 0 && !$("desc").value.trim()) return "Say in a sentence what the project is about.";
    return "";
  }
  function update() {  // keep what is typed, and say what is still needed
    draft.q = $("q").value; draft.notes = $("notes").value; draft.name = $("pname").value; draft.desc = $("desc").value;
    var need = missing(), mac = /Mac/.test(navigator.platform);
    $("about").hidden = !!picked("proj");
    $("go").textContent = GO[picked("part")];
    $("go").disabled = busy || !h.claude.found || !!need;
    $("hint").textContent = need || "Takes a few minutes, so grab a coffee. Uses your Claude plan. " + (mac ? "⌘" : "Ctrl") + " + Enter also starts.";
  }
  function start() {
    update(); if ($("go").disabled) return;
    busy = true; $("e").innerHTML = ""; update();
    api("/api/start", {project: picked("proj") || $("pname").value, description: $("desc").value, question: $("q").value, notes: $("notes").value, level: picked("lv"), stage: picked("part")})
      .then(function (r) { state.draft = blankDraft(); location.hash = "#/run/" + r.run; })
      .catch(function (e) { busy = false; update(); $("e").innerHTML = '<div class="err">' + esc(e.message) + "</div>"; });
  }
  function load(f) {
    if (!f) return;
    if (!/\.(md|txt)$/i.test(f.name) && !/^text\//.test(f.type)) { $("dropnote").textContent = "That isn't a text file. Use .md or .txt."; return; }
    var r = new FileReader();
    r.onload = function () { $("notes").value = ($("notes").value.trim() ? $("notes").value + "\n\n" : "") + r.result; $("dropnote").textContent = "Added " + f.name; update(); };
    r.readAsText(f);
  }
  $("q").oninput = $("notes").oninput = $("desc").oninput = update;
  $("pname").oninput = function () { this.value = this.value.replace(/\s+/g, "_").replace(/[^A-Za-z0-9_-]/g, "").replace(/^[_-]+/, ""); update(); };
  $("q").onkeydown = function (e) { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); start(); } };
  document.querySelectorAll("input[name=proj]").forEach(function (r) {
    r.onchange = function () {
      draft.project = r.value;
      if (!draft.level) document.querySelector("input[name=lv][value=" + levelOf(r.value) + "]").checked = true;  // what this project last used
      update(); if (!r.value) $("pname").focus();
    };
  });
  document.querySelectorAll("input[name=part]").forEach(function (r) { r.onchange = function () { draft.part = r.value; update(); }; });
  document.querySelectorAll("input[name=lv]").forEach(function (r) { r.onchange = function () { draft.level = r.value; }; });
  document.querySelectorAll("[data-ex]").forEach(function (b) { b.onclick = function () { $("q").value = EXAMPLES[b.getAttribute("data-ex")][1]; update(); $("q").focus(); }; });
  $("nfile").onchange = function () { load(this.files[0]); this.value = ""; };
  $("drop").ondragover = $("notes").ondragover = function (e) { e.preventDefault(); $("drop").classList.add("over"); };
  $("drop").ondragleave = $("notes").ondragleave = function () { $("drop").classList.remove("over"); };
  $("drop").ondrop = $("notes").ondrop = function (e) { e.preventDefault(); $("drop").classList.remove("over"); load(e.dataTransfer.files[0]); };
  $("go").onclick = start;
  update(); $("q").focus({preventScroll: true});
}

/* ---------------------------------------------------------------- run view */
function stop() { if (state.timer) clearTimeout(state.timer); state.timer = null; }
function openRun(id) {
  stop(); state.run = id; state.events = []; state.next = 0; state.meta = null; toc(); state.sig = ""; state.open = {}; state.closed = {}; state.feedSig = ""; state.seen = 0; state.mapDone = false;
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
    state.events = state.events.concat(v.events); state.next = v.next; state.meta = v.meta;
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
  $("main").classList.toggle("working", running);  // while the panel works, only the progress tracker shows
  var pill = running ? '<span class="pill run">Working…</span>' : m.status === "error" ? '<span class="pill bad">Stopped</span>' : '<span class="pill wait">Waiting for you</span>';
  $("head").innerHTML = pill + " <span class='muted'>" + esc(m.project) + "</span><h1>" + esc(m.question === "(continuing)" ? "Continuing session " + m.session : m.question) + "</h1>" +
    '<div class="row">' + (m.session && !running ? '<a class="btn" href="/s/' + encodeURIComponent(m.project) + "/" + m.session + '">Open the full session page</a>' : "") +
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
  toc();
}

function drawMap() {
  var ev = state.events.filter(function (e) { return e.k === "map"; })[0];
  state.hasMap = !!ev;
  if (!ev || state.mapDone) return;
  state.mapDone = true;
  $("mapbox").innerHTML = sec("map", "Literature map", '<p class="muted">' + ev.papers + " papers in " + ev.topics + " topics. Circles with ▾ open their description and papers; papers are links.</p>" + ev.html);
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
  var rows = d.order.filter(function (a) { return a.stage === "takes" && a.state === "done" && !a.failed && a.text; }).map(function (a) {
    var s = sections(a.text), p = PEOPLE[a.who] || PEOPLE.orchestrator;
    return '<tr><td><b style="color:' + p.c + '">' + p.n + "</b></td><td>" + inl(String(s.POSITION || s._ || "").trim().split("\n")[0]) + "</td><td>" + esc(String(s.CONFIDENCE || "").trim().split("\n")[0]) + "</td></tr>";
  });
  return rows.length ? '<article class="card"><b>Where they stand before the discussion</b><div class="scroll"><table><tr><th>Who</th><th>Position</th><th>Confidence</th></tr>' + rows.join("") + "</table></div></article>" : "";
}

function paperCard(e, i) {
  var names = {abstract: "Abstract", introduction: "Introduction", related_work: "Related work", method: "Method", experiments: "Experimental setup", results: "Results", discussion: "Discussion", limitations: "Limitations", conclusion: "Conclusion"};
  var order = ["abstract", "introduction", "related_work", "method", "experiments", "results", "discussion", "limitations", "conclusion"], sec = e.sections || {};
  var m = state.meta, href = "/p/" + encodeURIComponent(m.project) + "/" + encodeURIComponent(m.session) + "/paper.zip";
  return card("quill", "p" + i, "Draft " + (e.version || 1) + " · written from your results", "<p style=\"font-size:16px;font-weight:600\">" + esc(e.title || "Untitled") + "</p>" +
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
  var secs = [], count = {}, n = 0, seen = state.seen || 0;
  function add(kind, title, html) {  // consecutive pieces of one stage share a collapsible section
    var last = secs[secs.length - 1];
    if (!last || last.kind !== kind) {
      count[kind] = (count[kind] || 0) + 1;
      last = {kind: kind, title: title + (count[kind] > 1 ? " (" + count[kind] + ")" : ""), key: kind + "-" + count[kind], html: kind === "discussion" ? glanceHtml(d) : ""};
      secs.push(last);
    }
    last.html += html;
  }
  state.events.forEach(function (e, i) {
    if (e.k === "results_in") { add("results", "Results", '<article class="card"><b>Results checked against the plan</b><p class="muted">' + esc(e.coverage) + "</p>" + (e.readings ? clip("r" + i, md(e.readings)) : "") + "</article>"); return; }
    if (e.k === "paper") { add("draft", "Paper draft", paperCard(e, i)); return; }
    if (e.k === "error") { secs.push({html: '<div class="err">' + esc(e.text) + "</div>"}); return; }
    if (e.k === "code") { add("files", "Experiment code", '<article class="card"><b>Experiment code saved</b><p class="muted">' + esc(e.folder) + "</p><p>" + (e.files || []).map(function (f) { return "<code>" + esc(f) + "</code>"; }).join(" ") + "</p>" + ((e.run || []).length ? "<p>Run: " + e.run.map(function (r) { return "<code>" + esc(r) + "</code>"; }).join(" then ") + "</p>" : "") + ((e.warnings || []).length ? '<p class="muted">' + e.warnings.map(esc).join("; ") + "</p>" : "") + "</article>"); return; }
    if (e.k !== "agent" || e.state !== "done") return;
    var a = d.agents[e.id], p = PEOPLE[a.who] || PEOPLE.orchestrator, s = sections(a.text), key = "a" + e.id, fresh = i >= seen, title = STAGE_NAME[a.stage] || a.stage;
    if (a.failed) { secs.push({html: '<div class="err">' + p.n + " could not finish: " + esc(String(a.text).slice(0, 300)) + "</div>"}); return; }
    if (!String(a.text || "").trim() || a.stage === "levels" || a.stage === "paper") return;  // for a paper, the saved draft is what to read
    if (a.stage === "literature" && state.hasMap) return;  // the map above is the review
    var html;
    if (a.stage === "takes") {
      html = card(a.who, key, p.r + " · individual take", '<p style="font-size:16px;font-weight:600">' + inl(s.POSITION || s._ || a.text) + "</p>" + (s.CONFIDENCE ? '<span class="pill">' + esc(s.CONFIDENCE.trim()) + " confidence</span>" : "") + (s.REASONING ? clip(key, md(s.REASONING)) : ""), fresh);
    } else if (a.stage === "discussion") {
      n++; html = '<div class="msg ' + (n % 2 ? "" : "r") + '" style="--c:' + p.c + '">' + face(a.who) + '<div class="bubble' + (fresh ? " fresh" : "") + '"><span class="name">' + p.n + "</span>" + md(a.text) + "</div></div>";
    } else if (a.stage === "literature") {
      html = card(a.who, key, "Literature review", md(s.LANDSCAPE || a.text) + (s.GAPS ? "<h4>Gaps</h4>" + clip(key, md(s.GAPS)) : "") + (s.WORKS ? '<p class="muted">' + s.WORKS.split("\n").filter(function (x) { return x.trim(); }).length + " papers listed</p>" : ""), fresh);
    } else if (a.stage === "checks") {
      html = a.who === "lexi" ? card(a.who, key, "Prior art · literature on the directions proposed", priorArtHtml(a.text), fresh) : card(a.who, key, "Fact-check", factHtml(a.text), fresh);
    } else if (a.stage === "plan") {
      html = card(a.who, key, "Benchmark plan", clip(key, planHtml(a.text)), fresh);
    } else {
      html = card(a.who, key, STAGE_NAME[a.stage] || "Result", clip(key, md(a.text)), fresh);
    }
    add(a.stage, title, html);
  });
  state.seen = state.next;
  $("feed").innerHTML = secs.map(function (x) { return x.kind ? sec(x.key, x.title, x.html) : x.html; }).join("");
}

function drawAct(d) {
  var m = state.meta, box = $("act"), h = "", canResults = d.approved || d.resultsIn || d.stageSeen.code != null;
  var title = "Reply";
  if (m.status === "running") { box.innerHTML = ""; return; }
  // on the session page the recommendation is already above, so don't repeat the chat's copy of it
  var last = d.last && !(state.embedded && m.waiting === "checkpoint") ? '<div class="body">' + md(d.last) + "</div>" : "";
  if (m.status === "error") {
    title = "This run stopped"; h = '<div class="act-panel"><p class="muted">Your work so far is saved. You can send a message to carry on.</p>' + replyBox("Send") + "</div>";
  } else if (m.waiting === "part_done") {
    var scope = m.scope || "all", left = PARTS.filter(function (x) { return x[0] !== "all" && x[0] !== scope; });
    title = "What next"; h = '<div class="act-panel"><p><b>Done: ' + esc((PARTS.filter(function (x) { return x[0] === scope; })[0] || ["", "this part"])[1].toLowerCase()) + "</b></p>" + last +
      (m.session && !state.embedded ? '<p><a class="btn" href="/s/' + encodeURIComponent(m.project) + "/" + m.session + '">Open the full session page</a></p>' : "") +
      '<label class="f">Add another part to this session</label><div class="row">' + left.map(function (x) { return '<button class="btn" data-part="' + x[0] + '">' + x[1].replace("Just the ", "Add the ") + "</button>"; }).join("") + "</div>" +
      '<label class="f">Or send this part back with your comments</label><textarea id="reply" placeholder="What should change? The panel redoes this part with your guidance."></textarea><div class="row"><button class="btn primary" id="redo">Send back</button></div>' +
      (canResults || scope === "benchmark" ? resultsBox(false) : "") +
      '<p class="muted">Nothing here needs approving. Every part you add keeps what is already saved.</p><div id="e"></div></div>';
  } else if (m.waiting === "paper") {
    title = "Your paper draft"; h = '<div class="act-panel">' + last +
      '<label class="f">Ask Quill for changes</label><textarea id="reply" placeholder="For example: shorten the introduction, aim at a workshop paper, state the limitation about sample size"></textarea><div class="row"><button class="btn primary" id="revise">Revise the draft</button></div>' + (canResults ? resultsBox(false) : "") + '<div id="e"></div></div>';
  } else if (m.waiting === "checkpoint") {
    var after = d.resultsIn ? '<div class="row"><button class="btn" id="newdir">Send back: propose a new direction</button>' + (d.paperDone ? "" : '<button class="btn" id="paperbtn">Write the paper from these results</button>') + '<span class="muted">The results stay in the panel\'s context.</span></div>' : "";
    title = d.resultsIn ? "Your call on the results" : "Your call"; h = '<div class="act-panel">' + last + after +
      '<div class="row"><button class="btn green" id="approve">Approve this recommendation</button><select id="persona"><option value="">Adopt one persona\'s view instead…</option>' +
      ["Sage", "Flint", "Tinker", "Lexi"].map(function (n) { return "<option>" + n + "</option>"; }).join("") + '</select><button class="btn" id="approveP" disabled>Approve that</button></div>' +
      '<label class="f">Or send it back with your guidance</label><div class="chips row">' + ["@Sage", "@Flint", "@Tinker", "@Lexi"].map(function (n) { return '<button data-at="' + n + '">' + n + "</button>"; }).join("") +
      '<span class="muted">name who should redo their take; leave empty for everyone</span></div><textarea id="reply" placeholder="What should change?"></textarea><div class="row"><button class="btn primary" id="send">Send back</button></div>' + (canResults ? resultsBox(false) : "") + '<div id="e"></div></div>';
  } else if (m.waiting === "code_questions") {
    title = "Before Tinker writes the code"; h = '<div class="act-panel">' + last +
      '<label class="f">Format</label><div class="seg"><label><input type="radio" name="fmt" value="a Python script" checked>Python script</label><label><input type="radio" name="fmt" value="a Jupyter notebook (.ipynb)">Jupyter notebook</label></div>' +
      '<label class="f">Compute you have</label><textarea id="comp" placeholder="Where it runs (laptop, Colab, cloud, cluster), GPU and memory, how many, and how many hours you can spend"></textarea>' +
      '<label class="f">Already set up (optional)</label><textarea id="have" placeholder="Model weights, libraries or datasets to use; anything not to download"></textarea><div class="row"><button class="btn primary" id="codego">Write the code</button></div><div id="e"></div></div>';
  } else if (m.waiting === "results") {
    title = "Run it, then bring the results back"; h = '<div class="act-panel">' + last +
      '<p class="muted">Run the smoke test first. When the experiment finishes, choose <code>results/results.json</code>.</p>' + resultsBox(true) + '<div id="e"></div></div>';
  } else {
    h = '<div class="act-panel">' + last + replyBox("Send") + "</div>";
  }
  box.innerHTML = state.embedded ? (title === "Your call" ? "" : "<h3>" + title + "</h3>") + h : sec("call", title, h);
  bindAct(d);
  if (state.wasRunning) scrollTo(0, 0);  // the report just appeared: start at the top
}
function resultsBox(open) {
  return '<details class="rbox"' + (open ? " open" : "") + '><summary>Bring results back</summary><label class="f">Notes on this run (optional)</label>' +
    '<textarea id="rnote" placeholder="Anything the panel should know: a crashed seed, a changed setting, what looked odd. They are treated as your own account."></textarea>' +
    '<div class="row"><input type="file" id="rfile" accept=".json,application/json"><button class="btn primary" id="rsend" disabled>Check the results</button></div></details>';
}
function replyBox(label) { return '<textarea id="reply" placeholder="Type your reply"></textarea><div class="row"><button class="btn primary" id="send">' + label + '</button></div><div id="e"></div>'; }
function sent() {
  if (state.embedded) { location.href = "/#/run/" + state.run; return; }  // from the session page: go and watch the panel
  state.sig = ""; poll();
}
function say(text, btn) {
  if (btn) btn.disabled = true;
  api("/api/reply", {run: state.run, text: text}).then(sent).catch(function (e) { $("e").innerHTML = '<div class="err">' + esc(e.message) + "</div>"; if (btn) btn.disabled = false; });
}
function bindAct() {
  var a = $("approve"), s = $("send"), pe = $("persona");
  if (a) a.onclick = function () { say("approve", a); };
  if (pe) { pe.onchange = function () { $("approveP").disabled = !pe.value; }; $("approveP").onclick = function () { say("approve " + pe.value, $("approveP")); }; }
  document.querySelectorAll("[data-at]").forEach(function (b) { b.onclick = function () { var t = $("reply"); t.value = (b.getAttribute("data-at") + " " + t.value).replace(/\s+$/, " "); t.focus(); }; });
  if (s) s.onclick = function () { var t = $("reply").value.trim(); if (!t) { $("e").innerHTML = '<div class="err">Type something first.</div>'; return; } say(t, s); };
  function ask(text, btn) { btn.disabled = true; api("/api/paper", {run: state.run, text: text}).then(sent).catch(function (e) { $("e").innerHTML = '<div class="err">' + esc(e.message) + "</div>"; btn.disabled = false; }); }
  document.querySelectorAll("[data-part]").forEach(function (b) { b.onclick = function () { b.disabled = true; api("/api/stage", {run: state.run, part: b.getAttribute("data-part")}).then(sent).catch(function (e) { $("e").innerHTML = '<div class="err">' + esc(e.message) + "</div>"; b.disabled = false; }); }; });
  var rd = $("redo");
  if (rd) rd.onclick = function () { var t = $("reply").value.trim(); if (!t) { $("e").innerHTML = '<div class="err">Say what should change.</div>'; return; } rd.disabled = true; api("/api/stage", {run: state.run, part: state.meta.scope, text: t}).then(sent).catch(function (e) { $("e").innerHTML = '<div class="err">' + esc(e.message) + "</div>"; rd.disabled = false; }); };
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
  if (rs) rs.onclick = function () { rs.disabled = true; api("/api/results", {run: state.run, filename: rs.getAttribute("data-name"), text: body, note: ($("rnote") || {}).value || ""}).then(sent).catch(function (e) { $("e").innerHTML = '<div class="err">' + esc(e.message) + "</div>"; rs.disabled = false; }); };
}

/* ---------------------------------------------------------------- the box on a session page */
function embed(id, waited) {
  state.embedded = true; state.run = id;
  api("/api/run/" + id).then(function (v) {
    state.events = v.events; state.meta = v.meta;
    if (v.meta.status === "running") {
      $("act").innerHTML = '<p>The panel is working. <a href="/#/run/' + id + '">Watch its progress</a>.</p>';
      setTimeout(function () { embed(id, true); }, 2500);
    } else if (waited) location.reload();  // the report above has changed too
    else drawAct(derive());
  }).catch(function (e) { $("act").innerHTML = '<div class="err">' + esc(e.message) + "</div>"; });
}

/* ---------------------------------------------------------------- routing */
function route() {
  var m = location.hash.match(/^#\/run\/([a-f0-9]+)/);
  if (m) openRun(m[1]); else newQuestion();
}
if ($("act")) embed($("act").getAttribute("data-run"));  // a session page: only the answer box
else {
  window.addEventListener("hashchange", route);
  api("/api/home").then(function (h) { state.home = h; side(); route(); }).catch(function (e) { document.body.innerHTML = '<div class="err" style="margin:30px">' + esc(e.message) + "</div>"; });
}
})();
