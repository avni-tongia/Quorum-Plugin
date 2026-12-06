---
name: map
description: Add a literature map, hypotheses, checked numbers from the literature with the bars to clear, and a grouped glossary to a saved Quorum session.
argument-hint: <project> [session-id]
disable-model-invocation: true
allowed-tools: Read Agent WebFetch mcp__plugin_quorum_research__list_projects mcp__plugin_quorum_research__get_project_context mcp__plugin_quorum_research__get_session mcp__plugin_quorum_research__annotate_session mcp__plugin_quorum_research__show_page
---

Arguments: `$ARGUMENTS` — a project name and optionally a session id.

1. No arguments: call `list_projects`, show them, ask which one. Without a session id, call `get_project_context` and take the latest session.
2. Call `get_session`.
3. Read the **Knowledge map**, **Reported numbers**, **Targets** and **Glossary** rules in step 8 of `${CLAUDE_PLUGIN_ROOT}/skills/research/SKILL.md`. Build the map, targets and glossary **only from what the saved record says**: no new papers or claims.
   - Reported numbers need word-for-word quotes, which the record may not hold. Spawn `quorum:literature-reviewer` to open the record's key arXiv works and return only its **REPORTED NUMBERS** lines.
4. Call `annotate_session`. If it returns `graph_problems`, `evidence_problems` or `undefined_terms` that are really terms, fix them with one more call. A number marked `absent` is corrected or removed.
5. Call `show_page`. Then post a table `Gap | Hypothesis | Accept if | Reject if` and say in one line whether the page opened. If the session was already approved, say these hypotheses were written after approval.
