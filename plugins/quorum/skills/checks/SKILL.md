---
name: checks
description: Run just the checks: Lexi looks for prior work on each direction under consideration and says what is new; Verity confirms or flags the claims made. Nothing else.
argument-hint: <project> <question>   |   <project> <session-id> [guidance]
disable-model-invocation: true
allowed-tools: Agent Read WebSearch WebFetch mcp__plugin_quorum_research__list_projects mcp__plugin_quorum_research__create_project mcp__plugin_quorum_research__get_project_context mcp__plugin_quorum_research__get_session mcp__plugin_quorum_research__verify_citations mcp__plugin_quorum_research__save_session mcp__plugin_quorum_research__annotate_session mcp__plugin_quorum_research__show_page
---

Arguments: `$ARGUMENTS`: a project, then either a direction written as a question (a new session) or the id of a session that already exists (check what it contains).

Read `${CLAUDE_PLUGIN_ROOT}/skills/research/SKILL.md` and follow its **Rules for every step**, **The reading level**, **How it looks in the chat** and **1. Start**. If the second argument is exactly one session id that `get_session` finds, use that session; otherwise it is a new direction to check.

If a session id is followed by more text, that text is the researcher's **guidance** on this part: this is a send-back. Give it verbatim to every persona involved as binding context, and redo this part with it, replacing only this part's earlier result.

Do **only** this part:

1. **Prior art:** step 5 of the research skill, the **PRIOR-ART CHECK**. For a session, check the directions its takes and discussion are seriously considering; for a new question, check that one direction. At most 4.
2. **Facts:** only when the session already has takes or a discussion, spawn `quorum:fact-checker` as in step 5. For a new question there is nothing to fact-check yet; say so.
3. **Save:** call `save_session` with only `question`, `prior_art` and `fact_check` (reuse the `session_id` if there is one). Don't build a recommendation.
4. Call `show_page`. Post the prior-art check as a table `Direction | Closest prior work | What it already does | What is different | Verdict` and the fact-check as confirmed and flagged bullets.
5. Say the session id and what to run next: `/quorum:literature`, `/quorum:discuss` or `/quorum:benchmark`.

Nothing here needs approving. Stop after step 5.
