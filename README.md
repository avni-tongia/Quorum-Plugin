# Quorum for Claude Code

A research group that runs on Claude, from question to paper. A panel maps prior work, debates your question and recommends an experiment. **You make every decision.** Approve it and they write the code; bring results back and they weigh the real numbers, propose new directions if a hypothesis failed and, when you ask, draft the paper in LaTeX.

Version 0.13.2 · the plugin is in `plugins/quorum/`

## The panel

| | Name | Role | Model |
|---|---|---|---|
| 🧑‍✈️ | Orchestrator | Runs the session, writes the recommendation | your session's |
| 🧑‍🏫 | Lexi | Literature: maps prior work, checks directions against it | Sonnet |
| 🧓 | Sage | Domain expert: argues what is likely to work | Sonnet |
| 🧑‍⚖️ | Flint | Critic: finds the weak point in every proposal | Opus |
| 🧑‍🔧 | Tinker | Experiment designer: benchmark plan and code | Sonnet |
| 🕵️ | Verity | Fact-checker: confirms or flags claims | Sonnet |
| 🧑‍🎨 | Quill | Paper writer: drafts from verified papers and your results | Sonnet |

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

Needs `python3`, nothing else.

## Two ways to use it

| | Browser app | Claude session |
|---|---|---|
| You work in | a web page on your Mac | the Claude message box |
| You see | stages, faces, the literature map and discussion, live | text and tables |
| You decide with | buttons | typed replies |
| Best for | a whole question, watched end to end | quick runs, one part at a time |

Both use the same panel, checks and saved files.

---

# 1 · Browser app

Type `/quorum:web` in Claude, or run `python3 plugins/quorum/server/quorum_web.py`. A private link opens the app.

- **Start:** type a question (and notes), pick your reading level and how far to go: the whole session, or just the literature map, the discussion or the benchmark plan. Checks need a discussion, so add them after one.
- **Organise:** the left bar lists projects and their questions, each under a short title a small model writes once. **+ Project** starts a project, **+** beside one starts a question in it. Hover to rename or delete; deletes go to `~/QuorumResearch/.trash`.
- **Watch:** a stage bar and faces show who is working. The literature map (zoom and drag) appears when Lexi is done; takes, discussion, checks and the plan appear as they land.
- **Decide:** approve, adopt one persona's view, or send it back with comments. After a part, add another or redo it with your guidance. Answer Tinker's format and compute questions, bring `results.json` back with a note on the run, then ask for the paper and download the LaTeX.

**Sign in once.** The app runs Claude Code in the background, so its command line must be signed in (separately from the desktop app):

```bash
claude auth login
```

If `claude` isn't on your PATH, the app uses the copy inside the desktop app and shows the exact command; `QUORUM_CLAUDE` picks another copy. It runs on your Claude plan (it drops `ANTHROPIC_API_KEY`), is reachable only from this Mac with its private link, and never approves for you.

---

# 2 · Claude session

The chat shows text and tables; the map, charts and discussion bubbles are on the session page, which opens at each stop (`/quorum:view` reopens it). `<project>` is a short name (first use creates it); `<session>` is the 8-character id shown after a run.

| Command | What it does |
|---|---|
| `/quorum:research <project> <question>` | the whole session, then stops for your call |
| `/quorum:research <project> continue <session>` | pick a session up, or finish one built from parts |
| `/quorum:literature <project> <question or session>` | just the literature map, with published numbers to beat |
| `/quorum:discuss <project> <question or session>` | just the takes and debate |
| `/quorum:checks <project> <question or session>` | just the prior-art check and fact-check |
| `/quorum:benchmark <project> <question or session>` | just the benchmark plan; approve it to go on to code |
| `/quorum:code <project> <session> [format and compute]` | write the experiment code (script or notebook) |
| `/quorum:results <project> <session> <results.json> [notes]` | bring results back |
| `/quorum:paper <project> <session> [notes]` | draft the paper as a LaTeX project and zip |
| `/quorum:view`, `/quorum:snapshot <project> [session]` | open the session page, or a summary of where things stand |
| `/quorum:level <project> newcomer\|familiar\|expert [session]` | how things are explained |
| `/quorum:map <project> [session]` | add the map, charts and glossary to an older session |
| `/quorum:metrics [project]` | quality, usage and problems |

Parts keep what is already saved. Text after a session id sends that part back with your comments: `/quorum:discuss demo ab12cd34 Flint, be harder on the sample size`. To share notes, name the file in your question.

**Replies at a stop:** `approve` · `approve Flint` (adopt one view) · `@Flint @Tinker …` (only they redo) · `accept H1` / `reject H2 because …` · anything else sends it back with your guidance.

---

# How a session runs

1. **Literature:** Lexi maps what exists.
2. **Takes:** Sage, Flint and Tinker answer without seeing each other.
3. **Discussion and checks:** debate, prior-work check, fact-check.
4. **Recommendation** with a benchmark plan; it stops for your call.
5. **Code:** after approval, Tinker asks format and compute, then writes it.
6. **Results:** you run it and bring `results.json` back. If a hypothesis failed, the panel says what that rules out and proposes up to three new directions.
7. **Paper:** only when you ask, once the outcome is settled.

# Checked by code, not by a model

- Papers are looked up in OpenAlex and arXiv; quoted numbers are searched for in the arXiv paper
- Bars, averages and intervals are calculated; hypotheses and bars are frozen at approval; results files are checked against the plan
- The paper's tables come from your results file, its bibliography holds only verified papers, and anything untraceable is listed
- Easier-level rewrites can't add numbers

# Your files

In `~/QuorumResearch` (or `QUORUM_DATA_DIR`), never touched by installing or updating. Nothing leaves your computer.

```
<project>/sessions/<id>.html .md .json  each session
<project>/brief.md, decisions.md        running notes and approved decisions
<project>/experiments/, results/        prompts, code and results as received
<project>/paper/<session>/              LaTeX project and paper.zip
.web/, .trash/                          browser app runs and titles; deleted items
```

# Good to know

- It uses your Claude plan: about 15 helper runs for a whole session, fewer for one part. Keep `ANTHROPIC_API_KEY` unset.
- Quorum **never runs experiments**; generated code is only checked for syntax.
- "Could not verify" means no match was found, not that a paper doesn't exist.
- The paper is a draft: integers, years and whether a sentence fairly reads a paper aren't checked, and it isn't compiled here.
- Every persona is a Claude model, so their views are less independent than real colleagues'.

# How it is built

Claude Code skills (the commands), seven subagents and a bundled MCP server in standard-library Python that does everything exact. The browser app is a local Python server running `claude -p` and drawing its events in plain HTML, CSS and JavaScript.

```bash
python3 -m unittest discover tests
```

30 offline tests; add `QUORUM_TEST_NETWORK=1` for live citation checks.
