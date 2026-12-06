---
name: literature
description: Run just the literature part for a question: Lexi maps prior work as a connected map of topics, papers, gaps and hypotheses, with the published numbers to beat. No discussion, no recommendation.
argument-hint: <project> <question>   |   <project> <session-id> [guidance]
disable-model-invocation: true
allowed-tools: Agent Read WebSearch WebFetch mcp__plugin_quorum_research__list_projects mcp__plugin_quorum_research__create_project mcp__plugin_quorum_research__get_project_context mcp__plugin_quorum_research__get_session mcp__plugin_quorum_research__verify_citations mcp__plugin_quorum_research__save_session mcp__plugin_quorum_research__annotate_session mcp__plugin_quorum_research__show_page
---

Arguments: `$ARGUMENTS`: a project, then either a question (a new session) or the id of a session that already exists (add the literature to it).

Read `${CLAUDE_PLUGIN_ROOT}/skills/research/SKILL.md` and follow its **Rules for every step**, **The reading level**, **How it looks in the chat** and **1. Start**. If the second argument is exactly one session id that `get_session` finds, use that session; otherwise it is a new question.

If a session id is followed by more text, that text is the researcher's **guidance** on this part: this is a send-back. Give it verbatim to every persona involved as binding context, and redo this part with it, replacing only this part's earlier result.

Do **only** this part:

1. **Literature:** step 2 of the research skill (Lexi's LITERATURE REVIEW). Nobody else is spawned: no takes, no discussion, no recommendation.
2. **Map:** from Lexi's review, build `knowledge_graph` (`ideas`, `links`, `gaps`, and a falsifiable `hypothesis` for each gap with `accept_if` and `reject_if`), `reported_results` and a `glossary`, as described under **Knowledge map** and **Reported numbers** in step 8. Leave out `targets` and any plan: there is no plan yet.
3. **Save:** call `save_session` with only `question`, `notes_summary`, `literature`, `knowledge_graph`, `glossary` and `reported_results` (reuse the `session_id` if there is one). Fix any `graph_problems`, `undefined_terms` or `evidence_problems` as in step 8. Do not spawn the explainer; tell the human they can run `/quorum:level` for easier wording.
4. Call `show_page`. The chat can't draw the connected map, so say that the **map, the papers as links and the numbers to beat are on that page** (or in the browser app, `/quorum:web`).
5. Post the literature as the research skill shows it (a short landscape, a table of papers, the gaps, the hypotheses), then the session id and what to run next: `/quorum:discuss`, `/quorum:checks` or `/quorum:benchmark` with the same project and session id.

Nothing here needs approving. Stop after step 5.
