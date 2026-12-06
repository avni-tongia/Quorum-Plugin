---
name: level
description: Set how things are explained (newcomer, familiar or expert) and write the easier versions of a saved Quorum session for the page's level bar.
argument-hint: <project> <newcomer|familiar|expert> [session-id]
disable-model-invocation: true
allowed-tools: Agent mcp__plugin_quorum_research__list_projects mcp__plugin_quorum_research__get_project_context mcp__plugin_quorum_research__set_reading_level mcp__plugin_quorum_research__get_level_texts mcp__plugin_quorum_research__save_level_texts mcp__plugin_quorum_research__show_page
---

Arguments: `$ARGUMENTS` — a project, a level and optionally a session id.

1. Without a project and a level (`newcomer`, `familiar` or `expert`), call `list_projects`, explain the three levels in a line each, ask, and stop.
2. Call `set_reading_level`. Without a session id, call `get_project_context` and take the latest session.
3. So the page's level bar can switch both ways, spawn `quorum:explainer` twice **in parallel**, once with level `newcomer` and once with `familiar`, giving each the project and session id. Skip this if the project has no sessions.
4. Call `show_page`. Say in a few lines what was written, anything the explainer couldn't get accepted, and whether the page opened.
