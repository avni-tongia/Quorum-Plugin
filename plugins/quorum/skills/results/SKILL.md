---
name: results
description: Bring an experiment's results back into a Quorum session — the results file is checked against the approved benchmark plan by code, and the panel weighs the real numbers in a follow-up round.
argument-hint: <project> <session-id> <path-to-results.json> [your notes on the run]
disable-model-invocation: true
allowed-tools: Agent Read WebSearch WebFetch mcp__plugin_quorum_research__attach_results mcp__plugin_quorum_research__get_session mcp__plugin_quorum_research__get_project_context mcp__plugin_quorum_research__verify_citations mcp__plugin_quorum_research__save_session mcp__plugin_quorum_research__snapshot mcp__plugin_quorum_research__set_hypothesis mcp__plugin_quorum_research__annotate_session mcp__plugin_quorum_research__show_page
---

# Bring results back to a Quorum session

Arguments: `$ARGUMENTS`. They are the project, the session id, the path to the experiment's `results/results.json`, and optionally the researcher's own notes on the run (everything after the path), such as a crashed seed or a changed setting. If the first three are missing, ask for them and stop.

1. Call `attach_results` with `results_path`, and `note` set to the researcher's notes, verbatim, if they gave any.
   - **If it returns `matched: false`:** show the problems it lists and stop. Nothing was recorded. Usually the file's benchmark or condition names were changed from the results contract.
   - **If it matched:** post the returned `results_table` **exactly as given**, along with `coverage`, any `problems` and the `decision_criteria` that were set before the run. These numbers come straight from the file. Never restate, round or recompute one.
   - If `hypothesis_readings` is not empty, post it exactly as given and ask the human to settle each one (`accept H1`, `reject H2 because …`). Call `set_hypothesis` only when they do.
2. Continue the session as a follow-up round. Read `${CLAUDE_PLUGIN_ROOT}/skills/research/SKILL.md` and follow its **"Anything else is guidance"** procedure (step 9). The guidance is: *"Experiment results received"*, followed by the results table, the coverage line, any problems, and the decision criteria set before the run, verbatim. If there are notes, add them verbatim as *"The researcher's notes on this run: …"*, and treat them as the researcher's own account: report them, never override them. Then add: *"Weigh the actual numbers against these criteria. Say plainly where the results are ambiguous, and where missing cells or problems in the file limit what can be concluded."* Call `get_session` first, so every persona gets the previous round as context.
   - **If a hypothesis was not supported** (a code reading of `against` or `unclear`, a stop criterion met, or the human rejected it), also add: *"The hypothesis did not hold as stated. Say what the data does and does not rule out. Then propose up to three new directions the numbers point to, each a falsifiable hypothesis with accept and reject conditions written now, before any new result exists."* Spawn the PRIOR-ART CHECK on those directions, and recommend at most one with the reason, as the recommendation of this round. A negative result is a finding: say so.
3. Stop at the checkpoint as usual. The human decides what the results mean. End with **Your call**: `approve` to take the recommended next step as a new experiment, `approve <persona>`, or send it back with guidance (the results stay in the panel's context). If they would rather write up what was found, tell them to run `/quorum:paper <project> <session>`.
