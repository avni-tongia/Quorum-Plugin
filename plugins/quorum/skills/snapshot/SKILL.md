---
name: snapshot
description: Show a Quorum research snapshot — one session's decision, evidence, benchmark plan and results, or a whole project with a ledger of every recorded result. Built by code, not written by a model.
argument-hint: <project> [session-id]
disable-model-invocation: true
allowed-tools: mcp__plugin_quorum_research__snapshot mcp__plugin_quorum_research__list_projects
---

# Research snapshot

Arguments: `$ARGUMENTS`. They are a project, plus an optional session id.

- **No project given:** call `list_projects`, show the projects, and ask which one.
- **Otherwise:** call `snapshot` with the project, and the session id if one was given. Show the result **exactly as returned**, without summarising, editing or adding numbers, followed by the path it was saved to.
