---
name: benchmark
description: Run just the benchmark plan: Tinker designs the experiment, the conditions, the benchmarks and the bars to clear, for a direction or for what a session already recommends. You can approve it to go on to code.
argument-hint: <project> <direction or question>   |   <project> <session-id> [guidance]
disable-model-invocation: true
allowed-tools: Agent Read WebSearch WebFetch mcp__plugin_quorum_research__list_projects mcp__plugin_quorum_research__create_project mcp__plugin_quorum_research__get_project_context mcp__plugin_quorum_research__get_session mcp__plugin_quorum_research__verify_citations mcp__plugin_quorum_research__save_session mcp__plugin_quorum_research__annotate_session mcp__plugin_quorum_research__show_page mcp__plugin_quorum_research__record_decision mcp__plugin_quorum_research__save_experiment_prompt mcp__plugin_quorum_research__snapshot mcp__plugin_quorum_research__set_hypothesis
---

Arguments: `$ARGUMENTS`: a project, then either a direction in the human's words (a new session) or the id of a session that already exists (plan what it recommends, or its leading direction).

Read `${CLAUDE_PLUGIN_ROOT}/skills/research/SKILL.md` and follow its **Rules for every step**, **The reading level**, **How it looks in the chat** and **1. Start**. If the second argument is exactly one session id that `get_session` finds, use that session; otherwise it is a new direction.

If a session id is followed by more text, that text is the researcher's **guidance** on this part: this is a send-back. Give it verbatim to every persona involved as binding context, and redo this part with it, replacing only this part's earlier result.

Do **only** this part:

1. **Plan:** step 7 of the research skill (Tinker's BENCHMARK PLAN), for the session's recommendation, or for the direction the human gave. Give it the session's verified works and reported numbers if it has any.
2. **Bars:** if the session has `reported_results`, add `targets` as described under **Targets** in step 8; otherwise say plainly that there are no published numbers yet, so no bars, and that `/quorum:literature` would add them.
3. **Save:** call `save_session` with only `question`, `benchmark_plan`, and `targets` if any (reuse the `session_id` if there is one). Fix `plan_problems` as in step 8.
4. Call `show_page`. Post the plan as a table of conditions, a table of benchmarks, the decision criteria as proposals, and the bars to clear if any.
5. End with the research skill's **Your call**. The human's reply is handled exactly as in step 9 (`approve` records the decision, with the plan's objective as the outcome, and goes on to Tinker's questions about the code). Never approve for them.
