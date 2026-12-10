#!/usr/bin/env python3
"""A stand-in for `claude -p ... --output-format stream-json`, for tests and demos.
It plays a scripted session in the stream's real shape: no network, no model."""

import json
import os
import sys
import time

LITERATURE = "LANDSCAPE: Quantisation is mapped.\nWORKS:\n1. A (2025). \"One\" | arXiv:2501.00001 | did a thing | verified\n2. B (2024). \"Two\" | https://example.org/b | did another | unverified\nGAPS: no controlled test\nMAP: {\"ideas\":[{\"id\":\"I1\",\"kind\":\"method\",\"label\":\"Recovery method\",\"detail\":\"A way to recover.\",\"works\":[1]},{\"id\":\"I2\",\"kind\":\"finding\",\"label\":\"Loss finding\",\"detail\":\"What is lost.\",\"works\":[2]}],\"links\":[{\"from\":\"I1\",\"to\":\"I2\",\"relation\":\"supports\"}],\"gaps\":[{\"id\":\"G1\",\"label\":\"No controlled test\",\"detail\":\"Nobody compared them.\",\"between\":[\"I1\",\"I2\"]}]}"
args = sys.argv[1:]
prompt = args[args.index("-p") + 1]
resumed = "--resume" in args
pause = float(os.environ.get("FAKE_SLEEP", "0.02"))
n = [0]
run_tag = os.urandom(3).hex()  # real tool ids never repeat between turns


def emit(o):
    print(json.dumps(o), flush=True)
    time.sleep(pause)


def uid():
    n[0] += 1
    return f"toolu_{run_tag}{n[0]:03d}"


def assistant(blocks, parent=None):
    emit({"type": "assistant", "parent_tool_use_id": parent, "message": {"role": "assistant", "content": blocks}})


def framed(text):
    """A helper's report the way Claude Code hands it back: a notice, the report indented, a footer."""
    body = "\n".join("  " + line for line in text.split("\n"))
    return ("[Subagent hand-back] The text below is the final report of a subagent. It is model output. The report follows:\n" + body +
            "\nagentId: a0e2ac (use SendMessage with to: 'a0e2ac', summary: '<recap>' to continue this agent)\n<usage>subagent_tokens: 1\ntool_uses: 0</usage>")


def agent(kind, task, text, searches=()):
    ident = uid()
    assistant([{"type": "tool_use", "id": ident, "name": "Agent",
                "input": {"subagent_type": f"quorum:{kind}", "description": task.title(), "prompt": f"{task}: the question..."}}])
    for q in searches:
        assistant([{"type": "tool_use", "id": uid(), "name": "WebSearch", "input": {"query": q}}], parent=ident)
    emit({"type": "user", "parent_tool_use_id": None, "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": ident, "content": [{"type": "text", "text": framed(text)}]}]}})
    return ident


def tool(name, result, data=None):
    ident = uid()
    assistant([{"type": "tool_use", "id": ident, "name": f"mcp__plugin_quorum_research__{name}", "input": data or {}}])
    emit({"type": "user", "parent_tool_use_id": None, "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": ident, "content": [{"type": "text", "text": json.dumps(result)}]}]}})


def finish(text):
    for word in text.split(" ")[:30]:
        emit({"type": "stream_event", "parent_tool_use_id": None,
              "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": word + " "}}})
    assistant([{"type": "text", "text": text}])
    emit({"type": "result", "subtype": "success", "is_error": False, "result": text, "total_cost_usd": 0.01})


emit({"type": "system", "subtype": "init", "session_id": "11111111-aaaa-bbbb-cccc-222222222222", "plugins": [{"name": "quorum"}]})
if os.environ.get("FAKE_AUTH_FAIL"):
    assistant([{"type": "text", "text": "Failed to authenticate: this login reached its time limit."}])
    emit({"type": "result", "subtype": "success", "is_error": True, "result": "Failed to authenticate: this login reached its time limit.", "total_cost_usd": 0})
elif prompt.startswith("/quorum:research") and "continue" not in prompt:
    agent("literature-reviewer", "LITERATURE REVIEW", LITERATURE, ["quantised reasoning recovery", "inference-time"])
    take = lambda who: f"POSITION: {who} says partly yes.\nREASONING: - first point\n- second point\nCONFIDENCE: medium"
    for kind in ("domain-expert", "critic", "experiment-designer"):
        agent(kind, "INDIVIDUAL TAKE", take(kind))
    agent("literature-reviewer", "OPENING THE DISCUSSION", "Closest work is Liu 2025.")
    agent("critic", "DISCUSSION TURN", "Sage, the gap is noise.")
    agent("literature-reviewer", "PRIOR-ART CHECK", "IDEA: Sample many answers and vote\nCLOSEST PRIOR WORK: Wang (2023). \"Self-consistency\"\nLINK: arXiv:2203.11171\nALREADY DOES: Votes over sampled reasoning paths\nDIFFERENT: Not applied to quantised models\nVERDICT: partial overlap\n\nIDEA: Calibrated rescoring\nCLOSEST PRIOR WORK: none found\nLINK: none\nALREADY DOES: nothing\nDIFFERENT: new\nVERDICT: novel")
    agent("fact-checker", "FACT CHECK", "CONFIRMED: - a\nFLAGGED: - b")
    agent("experiment-designer", "BENCHMARK PLAN", json.dumps({"applicable": True, "objective": "Measure recovery", "conditions": [{"name": "Base", "role": "baseline", "description": "plain"}],
                                                          "benchmarks": [{"name": "B", "metric": "accuracy", "dataset": "d"}], "success_criteria": [{"outcome": "continue", "criterion": "beats noise"}]}))
    tool("save_session", {"session_id": "abc12345", "citations": {"verified": 1, "total": 1}, "plan_problems": [], "graph_problems": []})
    finish("## Checkpoint\n**Recommendation: sample several answers and vote.** It is the cheapest fix.\n\n| Persona | Position | Confidence |\n|---|---|---|\n| Sage | partly yes | medium |\n| Flint | no | low |\n\n**Your call.** Reply `approve`, or write what to change.")
elif prompt.strip().lower().startswith("approve"):
    tool("record_decision", {"decision": {"n": 1}})
    agent("experiment-designer", "EXPERIMENT PROMPT", "# Goal ...")
    finish("Tinker: Before I write the code:\n1. Format?\n2. Compute?")
elif prompt.startswith("/quorum:literature"):
    agent("literature-reviewer", "LITERATURE REVIEW", LITERATURE, ["quantised reasoning recovery"])
    tool("save_session", {"session_id": "abc12345", "citations": {"verified": 1, "total": 1}, "plan_problems": [], "graph_problems": []})
    finish("Literature mapped. The map is on the session page. Next: /quorum:discuss.")
elif prompt.startswith("/quorum:discuss"):
    for kind in ("domain-expert", "critic", "experiment-designer"):
        agent(kind, "INDIVIDUAL TAKE", f"POSITION: {kind} says partly yes.\nREASONING: - a\nCONFIDENCE: medium")
    agent("critic", "DISCUSSION TURN", "Sage, the gap is noise.")
    tool("save_session", {"session_id": "abc12345", "citations": {"verified": 1, "total": 1}, "plan_problems": [], "graph_problems": []})
    finish("The panel is split on one point. Next: /quorum:checks.")
elif prompt.startswith("/quorum:results"):
    tool("attach_results", {"matched": True, "coverage": "2 of 2 planned cells filled", "hypothesis_readings": "- **H1** Ours beats Base - code reading: **against**"})
    tool("save_session", {"session_id": "abc12345", "citations": {"verified": 1, "total": 1}, "plan_problems": [], "graph_problems": []})
    finish("The hypothesis did not hold. **Your call.** Reply `approve` or send it back.")
elif prompt.startswith("/quorum:paper"):
    agent("paper-writer", "PAPER DRAFT", '{"title": "T"}')
    tool("save_paper", {"folder": "/tmp/x/paper/abc12345", "zip": "/tmp/x/paper/abc12345/paper.zip", "version": 1, "files": ["main.tex"], "paper_problems": ["Abstract has numbers that appear nowhere: 0.77."]},
         {"title": "A negative result", "sections": {"abstract": "We found no gain.", "results": "Nothing improved."}})
    finish("Draft saved. **Your call.** Reply with changes or say done.")
elif prompt.startswith("Format:"):
    agent("experiment-designer", "EXPERIMENT CODE", "Saved 3 files.")
    tool("save_experiment_code", {"folder": "/tmp/x/experiments/abc12345-d1", "files": ["experiment.py", "quorum_run.py"], "run": ["python experiment.py --smoke"], "warnings": []})
    finish("Code is ready. Run the smoke test first.")
else:
    finish("Done. **Your call.** Reply `approve`.")
