---
name: discuss
description: Run just the discussion for a question: Sage, Flint and Tinker give independent takes, then debate with Lexi. No recommendation and nothing to approve.
argument-hint: <project> <question>   |   <project> <session-id> [guidance]
disable-model-invocation: true
allowed-tools: Agent Read WebSearch WebFetch mcp__plugin_quorum_research__list_projects mcp__plugin_quorum_research__create_project mcp__plugin_quorum_research__get_project_context mcp__plugin_quorum_research__get_session mcp__plugin_quorum_research__verify_citations mcp__plugin_quorum_research__save_session mcp__plugin_quorum_research__annotate_session mcp__plugin_quorum_research__show_page
---

Arguments: `$ARGUMENTS`: a project, then either a question (a new session) or the id of a session that already exists (add the discussion to it).

Read `${CLAUDE_PLUGIN_ROOT}/skills/research/SKILL.md` and follow its **Rules for every step**, **The reading level**, **How it looks in the chat** and **1. Start**. If the second argument is exactly one session id that `get_session` finds, use that session; otherwise it is a new question.

If a session id is followed by more text, that text is the researcher's **guidance** on this part: this is a send-back. Give it verbatim to every persona involved as binding context, and append a new round `n+1` with `guidance` set to it, as in step 9 of the research skill (the earlier rounds stay).

Do **only** this part:

1. **Takes and discussion:** steps 3 and 4 of the research skill. If the session has Lexi's literature, give it to every persona; if not, say so at the top, and have the personas mark any paper they name as unchecked. Lexi still opens the discussion (searching only for work close to the proposals on the table).
2. **Save:** call `save_session` with only `question`, `notes_summary`, `panel`, `rounds` and a `glossary` of the terms used (reuse the `session_id` if there is one). A later save keeps what is already stored, so the literature stays. Don't write a recommendation or plan.
3. Call `show_page`, and post the takes and the discussion as the research skill shows them, then in plain language: where the panel agrees, where it disagrees and what is still open, with a table `Persona | Position | Confidence`.
4. Say the session id and what to run next: `/quorum:checks` for prior art and fact-checking, `/quorum:benchmark` for a plan, or `/quorum:research <project> continue <session>` for the recommendation and the full checkpoint.

Nothing here needs approving. Stop after step 4.
