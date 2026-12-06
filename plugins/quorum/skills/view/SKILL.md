---
name: view
description: Open a saved Quorum session as an easy-to-read web page in the browser.
argument-hint: <project> [session-id]
disable-model-invocation: true
allowed-tools: mcp__plugin_quorum_research__list_projects mcp__plugin_quorum_research__show_page
---

Arguments: `$ARGUMENTS` — a project name and optionally a session id.

- No arguments: call `list_projects`, show them, ask which one.
- Otherwise call `show_page` (without a session id it opens the project's latest session), then say in one line whether it opened and give the file path. Don't summarise the session.
