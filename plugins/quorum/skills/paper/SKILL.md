---
name: paper
description: Draft the research paper for a Quorum session that has results: a LaTeX project and a zip, for whichever LaTeX editor you use. Numbers, tables and citations are checked by code.
argument-hint: <project> <session-id> [venue, length or changes]
disable-model-invocation: true
allowed-tools: Agent Read mcp__plugin_quorum_research__get_session mcp__plugin_quorum_research__get_paper_inputs mcp__plugin_quorum_research__save_paper mcp__plugin_quorum_research__snapshot
---

Arguments: `$ARGUMENTS`: a project, a session id, and optionally notes (a venue, a length, or changes to an earlier draft). If the project or session is missing, ask for it and stop.

1. Call `get_paper_inputs`. If it says the session has no results, say so plainly and tell the human to bring results back with `/quorum:results` first. Stop: a paper is written from real numbers.
2. Spawn `quorum:paper-writer` and give it the project, the session id and the human's notes verbatim. It returns one JSON object: `title` and the sections.
3. Call `save_paper` with its `title` and sections, unchanged. The title and authors are the human's to change, so leave `authors` out unless they gave them.
4. If the result lists `paper_problems`, send them back to `quorum:paper-writer` once with the instruction to fix only those, then call `save_paper` again. Never edit its words yourself and never add a number or citation.
5. Post, in this order:
   - **The draft** in a few lines: title, the abstract as written, and the version.
   - **What the results showed**, as a table `Hypothesis | Reading | Your call`, from `get_paper_inputs`, exactly as given.
   - **Open problems**: any `paper_problems` that remain, in plain words. Say that these sentences must be fixed or removed before the draft is shared.
   - **How to use it**: the folder and the zip path, then: "Open main.tex, or the zip, in your LaTeX editor (in Overleaf, New Project then Upload Project). It was not compiled here."
   - **Limits**: it is a draft; every persona is a Claude model; code checked citations and decimal numbers, not whether a sentence is a fair reading of a paper.
6. Finish with: **Your call.** Reply with what to change and Quill will revise, or say you are done.

If the human asks for changes, spawn `quorum:paper-writer` again with their words and call `save_paper` again; this makes the next version. Never run anything. Quorum does not run experiments or compile the paper.
