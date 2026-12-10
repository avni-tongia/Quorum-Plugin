# Quorum for Claude Code

A research group that runs on Claude, from question to paper. You bring a question; a panel maps prior work, debates it and recommends an experiment. **You make every decision.** When you approve, it writes the experiment code; when you bring results back, the panel weighs the real numbers, proposes a new direction if the hypothesis failed, and, once you have settled the outcome and ask for it, drafts the paper in LaTeX.

Version 0.13.2 · the plugin is in `plugins/quorum/`

## The panel

| | Name | Role | What they do | Model |
|---|---|---|---|---|
| 🧑‍✈️ | Orchestrator | Session lead | Runs the session and writes the recommendation | your session's |
| 🧑‍🏫 | Lexi | Literature reviewer | Maps prior work and checks each direction against it | Sonnet |
| 🧓 | Sage | Domain expert | Brings field knowledge and argues what is likely to work | Sonnet |
| 🧑‍⚖️ | Flint | Critic | Finds the weak point in every proposal | Opus |
| 🧑‍🔧 | Tinker | Experiment designer | Writes the benchmark plan and the experiment code | Sonnet |
| 🕵️ | Verity | Fact-checker | Confirms or flags the claims made in the discussion | Sonnet |
| 🧑‍🎨 | Quill | Paper writer | Drafts the paper from your verified papers and results | Sonnet |

An extra helper, the explainer, rewrites sessions for easier reading levels.

## Install

**Desktop app (Code tab):** build the zip, then choose it in **Upload a plugin**.

```bash
cd plugins/quorum && zip -qr ../../dist/quorum.zip .claude-plugin .mcp.json agents skills server -x '*__pycache__*'
```

**Terminal:**

```bash
claude plugin marketplace add avni-tongia/Quorum-Plugin
```

```bash
claude plugin install quorum@quorum-local
```

Needs `python3`. Nothing else to install.

## Two ways to use it

| | In a Claude session | In the browser app |
|---|---|---|
| You work in | the Claude message box | a web page on your own Mac |
| You see | text and tables in the chat | stages, faces, the literature map, discussion bubbles and tables, live |
| You decide with | typed replies | buttons |
| Best for | quick runs, one part at a time, your own flow | a whole question end to end, watched as it happens |

Both use the same panel, the same code checks and the same saved files.

---

# 1 · In a Claude session

The chat shows text and tables. It **cannot draw the literature map, the benchmark charts or the face-and-bubble discussion**. Those are on the session page, which Quorum opens in your browser at each stop and which `/quorum:view` reopens. For a live visual run, use the browser app (part 2).

## Commands

Type these in the Claude message box. `<project>` is a short name (the first use creates it); `<session>` is the 8-character id shown after a run.

### Run a whole question

| Command | What it does |
|---|---|
| `/quorum:research <project> <question>` | literature, takes, discussion, checks, recommendation and benchmark plan, then stops for your call |
| `/quorum:research <project> continue <session>` | pick a session up again, or finish one built from parts |

### Run just one part

Each works on a new question **or** on a session you already have, and every part you add keeps what is already saved. Add text after a session id to send that part back with your comments, for example `/quorum:discuss demo ab12cd34 Flint, be harder on the sample size`.

| Command | Runs | Leaves out |
|---|---|---|
| `/quorum:literature <project> <question or session>` | Lexi's review as a map of topics, papers, gaps and hypotheses, with the published numbers to beat | discussion, recommendation |
| `/quorum:discuss <project> <question or session>` | independent takes from Sage, Flint and Tinker, then the debate | literature review, recommendation |
| `/quorum:checks <project> <question or session>` | prior-art check on the directions, and a fact-check | everything else |
| `/quorum:benchmark <project> <question or session>` | Tinker's benchmark plan and the bars to clear; you can approve it to go on to code | everything before the plan |

For example, only a literature map: `/quorum:literature demo What recovers reasoning in quantised models?`. Add the discussion to it later: `/quorum:discuss demo ab12cd34`.

### After you approve

| Command | What it does |
|---|---|
| `/quorum:code <project> <session> [format and compute]` | write or rewrite the experiment code (script or notebook) |
| `/quorum:results <project> <session> <results.json> [your notes]` | bring results back, with your own notes on the run if you have any; if a hypothesis failed, the panel proposes new directions |
| `/quorum:paper <project> <session> [notes]` | draft the paper as a LaTeX project and a zip |

### Look at things and settings

| Command | What it does |
|---|---|
| `/quorum:view <project> [session]` | open a session as a web page |
| `/quorum:snapshot <project> [session]` | where a session or project stands |
| `/quorum:level <project> newcomer\|familiar\|expert [session]` | set how things are explained |
| `/quorum:map <project> [session]` | add the map, charts and glossary to an older session |
| `/quorum:metrics [project]` | quality, usage and problems |
| `/quorum:web` | start the browser app (part 2) |

To share your notes, name the file in your question: "my notes are in ~/notes.md".

## Replies at a stop

| Reply | Effect |
|---|---|
| `approve` | accept the recommendation |
| `approve Flint` | adopt one persona's view instead |
| anything else | send it back with your guidance (results stay in context) |
| `@Flint @Tinker …` | only those two redo their takes |
| `accept H1` · `reject H2 because …` | settle a hypothesis |

---

# 2 · In the browser app

Everything above, end to end, on one page, with the progress drawn as it happens.

```bash
python3 plugins/quorum/server/quorum_web.py
```

or type `/quorum:web` in Claude. A private link opens the app.

**Start.** Type a question and notes, pick your reading level, and choose **what you want**: the whole session, or just the literature map, the discussion or the benchmark plan. The checks aren't offered on their own here, since they need a discussion to check; add them once one exists.

**Organise.** The left bar lists your projects and their questions.
- **+ Project** at the top starts a new project; the **+** beside a project starts a question in it
- Each question is listed under a short title (2 to 5 words) that a small model writes once; hover to see the full question
- Hover a question or project to **rename** it or **delete** it. Deleting moves it to `~/QuorumResearch/.trash`, where you can get it back; both are refused while the panel is still working on it

**Watch.**
- A stage bar and the panel's faces show who is working and who has finished
- The literature map appears as soon as Lexi is done: topics, papers as links, gaps and hypotheses; you can zoom and drag it
- Takes, discussion bubbles, the prior-art and fact-check tables and the benchmark plan appear as they land

**Decide, with buttons.**
- Approve, adopt one persona's view, or send it back with your comments in a text box; after results, send it back for a new direction
- Every stop has a comment box, including after a part run on its own, which the panel redoes with your guidance
- When a part is done, add another to the same session (the discussion, the checks, the plan)
- Answer Tinker's format and compute questions, then bring `results.json` back with a note of your own about the run (a crashed seed, a changed setting). You can bring results back from any stop that follows an approved plan, and the panel treats your note as your account of the run
- Ask for the paper and download the LaTeX project

### Signing in (browser app only)

The browser app starts Claude Code in the background, so it needs **Claude Code's command-line login**. This is separate from signing in to the Claude desktop app, so you can be signed in to one and not the other. In a Claude session you don't need this: the plugin uses that session's login.

Sign in once, in a terminal:

```bash
claude auth login
```

If `claude` isn't found on your PATH, the app uses the copy bundled inside the Claude desktop app, and the page shows the exact command to run, with its full path, when you aren't signed in. To use a different copy, set `QUORUM_CLAUDE` to its path.

It runs on your Claude plan: the app removes `ANTHROPIC_API_KEY` for its background process, so nothing is billed to an API account. Quorum never sees or stores your login. The app is reachable only from this Mac and only with its private link, and it never approves for you.

---

# How a full session runs

1. **Literature:** Lexi maps what exists.
2. **Independent takes:** Sage, Flint and Tinker answer without seeing each other.
3. **Discussion and checks:** debate, prior-work check, fact-check.
4. **Recommendation:** with a benchmark plan. It stops for your call.
5. **Code:** after approval, Tinker asks for format (script or notebook) and compute, then writes it.
6. **Results:** you run it, bring `results.json` back, and the panel weighs it. If a hypothesis did not hold, the panel says what that rules out and proposes up to three new directions; send it back with your guidance to take one further.
7. **Paper:** only when you ask for it, after the back and forth is done and you have settled the outcome. Quill drafts the sections from the verified papers and your real numbers; code builds the tables and bibliography and checks it.

Steps 1 to 4 can each be run alone (see **Run just one part**).

# Features

**Session page** (opens at each stop, works offline)
- Side navigation, a face for each persona, discussion as chat bubbles
- Reading-level bar: **New to the field · Some background · Expert**
- Literature map: topics, papers with links, gaps and hypotheses as a graph
- Charts of published results against stop, worth-pursuing and proposed publishable bars
- Glossary grouped by category
- Prior-art check as a table (closest work, what it already does, what is new, verdict), and tables for where the panel stands and how the recommendation compares

**Paper**
- A LaTeX project (`main.tex`, sections, results and hypothesis tables, `references.bib`) and `paper.zip`. Open it in any LaTeX editor (in Overleaf, New Project then Upload Project)
- Quill's prose is escaped by code, so nothing can run a LaTeX command; results tables come from your results file; the bibliography holds only papers verified by code
- Anything it cannot trace is listed: a citation that isn't a verified paper, a decimal or percentage that isn't in your results, an abstract that claims an improvement when every reading is against
- Negative results are written up as negative results

**Experiments**
- Benchmark plan and a ready-to-paste coding-agent prompt
- Short experiment code that checkpoints every sample and resumes after a crash
- Hypotheses and bars frozen at approval, before any result exists

**Checked by code, not by a model**
- Papers are looked up in OpenAlex and arXiv
- Published numbers and quotes are searched for in the arXiv paper
- Bars, averages and intervals are calculated; results files are checked against the plan
- Approval is refused if any part of a plan would be lost
- Easier-level rewrites can't add new numbers

# Your files

Created automatically the first time you use Quorum, in `~/QuorumResearch` (change with `QUORUM_DATA_DIR`). Installing or updating the plugin never touches it. Nothing is sent to a Quorum server: everything stays on your computer.

```
<project>/brief.md, decisions.md        running notes and approved decisions
<project>/sessions/<id>.html .md .json  each session
<project>/experiments/                  prompts and code
<project>/paper/<session>/              LaTeX project and paper.zip
<project>/results/, snapshots/          results as received, and summaries
.metrics/, metrics.html                 monitoring
.web/                                   the browser app's runs and question titles
.trash/                                 anything deleted in the browser app, to restore by hand
```

# Good to know

- It uses your Claude plan: about 15 helper runs for a whole round, fewer for one part, plus 2 for reading levels. The browser app adds one small Haiku call to title new questions. Keep `ANTHROPIC_API_KEY` unset, or you may be billed through the API.
- Quorum **never runs experiments**. Generated code is only checked for syntax and structure.
- "Could not verify" means no match was found, not that a paper doesn't exist.
- A quoted number being in a paper doesn't prove it was read from the right row.
- A "publishable" bar is a proposal, not a guarantee.
- A discussion run without a literature review has no verified papers behind it; the personas mark any paper they name as unchecked.
- The paper is a draft. Code checks citations and decimal numbers, not whether a sentence is a fair reading of a paper; integers and years are not checked. It is not compiled here (no LaTeX on this machine), and there is no editor connector: you open the files in whichever LaTeX editor you use.
- Every persona is a Claude model, so their views are less independent than real colleagues'.
- `/quorum:metrics` reads counts from Claude Code's local logs of Quorum sessions.

# How it is built

| Part | What it is |
|---|---|
| Plugin | Claude Code skills (the commands), seven subagents (the panel, the explainer and Quill) and a bundled MCP server |
| MCP server | Python, standard library only. It does everything that must be exact: looks citations up in OpenAlex and arXiv, searches papers for quoted numbers, computes bars and intervals, freezes hypotheses at approval, checks results files, and builds the paper's LaTeX |
| Browser app | A local Python server that runs Claude Code in the background (`claude -p`, streaming JSON) and turns its events into stages, faces and cards. Loopback only, private link, never approves for you |
| Pages | HTML, CSS and plain JavaScript, with the literature map drawn as SVG by code |
| Tests | 30 offline tests on Python 3.9 and 3.14, including a scripted stand-in for `claude -p` that plays a whole session |

# Tests

```bash
python3 -m unittest discover tests
```

Add `QUORUM_TEST_NETWORK=1` in front to include live citation checks.
