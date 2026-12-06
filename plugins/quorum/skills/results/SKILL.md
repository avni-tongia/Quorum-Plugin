---
name: results
description: Bring an experiment's results back into a Quorum session — the results file is checked against the approved benchmark plan by code, and the panel weighs the real numbers in a follow-up round.
argument-hint: <project> <session-id> <path-to-results.json>
disable-model-invocation: true
allowed-tools: Agent Read WebSearch WebFetch mcp__plugin_quorum_research__attach_results mcp__plugin_quorum_research__get_session mcp__plugin_quorum_research__get_project_context mcp__plugin_quorum_research__verify_citations mcp__plugin_quorum_research__save_session mcp__plugin_quorum_research__snapshot mcp__plugin_quorum_research__set_hypothesis mcp__plugin_quorum_research__annotate_session mcp__plugin_quorum_research__show_page
---

# Bring results back to a Quorum session

Arguments: `$ARGUMENTS`. They are the project, the session id, and the path to the experiment's `results/results.json`. If any is missing, ask for it and stop.

1. Call `attach_results` with `results_path`.
   - **If it returns `matched: false`:** show the problems it lists and stop. Nothing was recorded. Usually the file's benchmark or condition names were changed from the results contract.
   - **If it matched:** post the returned `results_table` **exactly as given**, along with `coverage`, any `problems` and the `decision_criteria` that were set before the run. These numbers come straight from the file. Never restate, round or recompute one.
   - If `hypothesis_readings` is not empty, post it exactly as given and ask the human to settle each one (`accept H1`, `reject H2 because …`). Call `set_hypothesis` only when they do.
2. Continue the session as a follow-up round. Read `${CLAUDE_PLUGIN_ROOT}/skills/research/SKILL.md` and follow its **"Anything else is guidance"** procedure (step 9). The guidance is: *"Experiment results received"*, followed by the results table, the coverage line, any problems, and the decision criteria set before the run, verbatim. Then add: *"Weigh the actual numbers against these criteria. Say plainly where the results are ambiguous, and where missing cells or problems in the file limit what can be concluded."* Call `get_session` first, so every persona gets the previous round as context.
3. Stop at the checkpoint as usual. The human decides what the results mean.
