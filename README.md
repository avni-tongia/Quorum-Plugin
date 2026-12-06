# Quorum for Claude Code

A research group that runs on Claude. You bring a question; a panel maps prior work, debates it and recommends an experiment. **You make every decision.** When you approve, it writes the experiment code; when you bring results back, the panel weighs the real numbers.

Version 0.11.3 · the plugin is in `plugins/quorum/`

## How it is built

- **Claude Code plugin:** slash commands (skills), five persona subagents plus an explainer, and a bundled MCP server. The main session is the Orchestrator.
- **Everything exact is code, not a model:** a stdlib-only Python MCP server (JSON-RPC over stdio) looks citations up in OpenAlex and arXiv, searches papers for the quoted numbers, computes the bars and intervals, freezes hypotheses at approval, and validates results files.
- **Browser app:** a local stdlib HTTP server runs Claude Code headlessly (`claude -p --output-format stream-json`), turns its event stream into stages, faces and cards, and draws the literature map and tables. Private link, loopback only, never approves for you.
- **Tests:** 24 offline tests on Python 3.9 and 3.14, including a scripted stand-in for `claude -p` that plays a whole session.

## The panel

| | Who | Job | Model |
|---|---|---|---|
| 🧑‍✈️ | Orchestrator | runs the session, writes the recommendation | your session's |
| 🧑‍🏫 | Lexi | literature and prior-work checks | Sonnet |
| 🧓 | Sage | domain expertise | Sonnet |
| 🧑‍⚖️ | Flint | finds the weak point | Opus |
| 🧑‍🔧 | Tinker | benchmark plan and experiment code | Sonnet |
| 🕵️ | Verity | fact-checking | Sonnet |

An extra helper, the explainer, rewrites sessions for easier reading levels.

## Install

**Desktop app (Code tab):** build the zip, then choose it in **Upload a plugin**.

```bash
cd plugins/quorum && zip -qr ../../dist/quorum.zip .claude-plugin .mcp.json agents skills server -x '*__pycache__*'
```

**Terminal:**

```bash
claude plugin marketplace add avni-tongia/quorum-claude-plugin
```

```bash
claude plugin install quorum@quorum-local
```

Needs `python3`. Nothing else to install.

## Run it in the browser

```bash
python3 plugins/quorum/server/quorum_web.py
```

or type `/quorum:web` in Claude. A private link opens a page where you can:

- type a question (and notes), and watch each helper work: stages, who is thinking or searching, and each take and discussion turn as it lands
- approve, adopt one persona's view or send it back, all with buttons
- answer Tinker's format and compute questions, then load `results.json` back

The app runs Claude Code in the background (`claude -p`) on your plan. **Sign in once** in a terminal with `claude auth login`; if you aren't signed in the page says so. It is reachable only from this Mac and only with its link, and it never approves for you.

## Commands

Type these in the Claude message box.

| Command | What it does |
|---|---|
| `/quorum:web` | open the browser app: run a whole session and watch the panel work |
| `/quorum:research <project> <question>` | start a research session (creates the project the first time) |
| `/quorum:research <project> continue <session>` | pick a session up again |
| `/quorum:code <project> <session> [format and compute]` | write or rewrite the code for an approved experiment |
| `/quorum:results <project> <session> <results.json>` | bring results back for the panel to weigh |
| `/quorum:view <project> [session]` | open a session as a web page |
| `/quorum:snapshot <project> [session]` | where a session or project stands |
| `/quorum:level <project> newcomer\|familiar\|expert [session]` | set how things are explained |
| `/quorum:map <project> [session]` | add the map, charts and glossary to an older session |
| `/quorum:metrics [project]` | quality, usage and problems |

To share your notes, name the file in your question: "my notes are in ~/notes.md".

## Replies during a session

| Reply | Effect |
|---|---|
| `approve` | accept the recommendation |
| `approve Flint` | adopt one persona's view instead |
| anything else | send it back with your guidance |
| `@Flint @Tinker …` | only those two redo their takes |
| `accept H1` · `reject H2 because …` | settle a hypothesis |

## How a session runs

1. **Literature:** Lexi maps what exists.
2. **Independent takes:** Sage, Flint and Tinker answer without seeing each other.
3. **Discussion and checks:** debate, prior-work check, fact-check.
4. **Recommendation:** with a benchmark plan. It stops for your call.
5. **Code:** after approval, Tinker asks for format (script or notebook) and compute, then writes it.
6. **Results:** you run it, bring `results.json` back, and the panel weighs it.

## Features

**Session page** (opens at each checkpoint, works offline)
- Side navigation, a face for each persona, discussion as chat bubbles
- Reading-level bar: **New to the field · Some background · Expert**
- Literature map: topics, papers with links, gaps and hypotheses as a graph
- Charts of published results against stop, worth-pursuing and proposed publishable bars
- Glossary grouped by category
- Prior-art check as a table (closest work, what it already does, what is new, verdict), and tables for where the panel stands and how the recommendation compares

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

## Your files

Kept in `~/QuorumResearch` (change with `QUORUM_DATA_DIR`), so updating the plugin never touches them.

```
<project>/brief.md, decisions.md        running notes and approved decisions
<project>/sessions/<id>.html .md .json  each session
<project>/experiments/                  prompts and code
<project>/results/, snapshots/          results as received, and summaries
.metrics/, metrics.html                 monitoring
```

## Good to know

- It uses your Claude plan: about 15 helper runs a round, plus 2 for reading levels. Keep `ANTHROPIC_API_KEY` unset, or you may be billed through the API.
- Quorum **never runs experiments**. Generated code is only checked for syntax and structure.
- "Could not verify" means no match was found, not that a paper doesn't exist.
- A quoted number being in a paper doesn't prove it was read from the right row.
- A "publishable" bar is a proposal, not a guarantee.
- Every persona is a Claude model, so their views are less independent than real colleagues'.
- `/quorum:metrics` reads counts from Claude Code's local logs of Quorum sessions.

## Tests

```bash
python3 -m unittest discover tests
```

Add `QUORUM_TEST_NETWORK=1` in front to include live citation checks.
