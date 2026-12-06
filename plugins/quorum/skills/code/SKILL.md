---
name: code
description: Have Tinker write (or rewrite) the code for an approved Quorum experiment, as a Python script or notebook, with checkpoints, sized to your compute.
argument-hint: <project> <session-id> [format and compute]
disable-model-invocation: true
allowed-tools: Agent Read mcp__plugin_quorum_research__get_session mcp__plugin_quorum_research__get_project_context mcp__plugin_quorum_research__get_experiment_spec mcp__plugin_quorum_research__save_experiment_code
---

Arguments: `$ARGUMENTS` — a project, a session id, and optionally the format and compute.

1. Call `get_session`. Without an approved decision that has a benchmark plan, say so and stop: code is written only for what the human approved.
2. Follow **Code the experiment (after approval)** in `${CLAUDE_PLUGIN_ROOT}/skills/research/SKILL.md`. If the arguments already give both the format and the compute, don't ask again.
