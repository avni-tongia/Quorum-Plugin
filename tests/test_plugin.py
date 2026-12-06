"""Tests for the Quorum plugin. Standard library only: `python3 -m unittest discover tests`.

Network-dependent checks (citation lookups against OpenAlex and arXiv) run only
with QUORUM_TEST_NETWORK=1; everything else is offline and writes only to a
temporary data folder.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ROOT = REPO / "plugins" / "quorum"  # the plugin; REPO is also a one-plugin marketplace
sys.path.insert(0, str(ROOT / "server"))

from core import avatars, benchmark, evidence, knowledge, levels, mapview, metrics, page, paper  # noqa: E402
from quorum_mcp import TOOLS  # noqa: E402

NETWORK = os.environ.get("QUORUM_TEST_NETWORK") == "1"
BUILTIN_TOOLS = {"Agent", "Read", "Write", "Edit", "Bash", "Glob", "Grep", "WebSearch", "WebFetch"}
MCP_PREFIX = "mcp__plugin_quorum_research__"


def frontmatter(path: Path) -> dict:
    text = path.read_text()
    assert text.startswith("---\n"), f"{path}: frontmatter must start on line 1"
    block = text.split("\n---\n", 1)[0][4:]
    fields = {}
    for line in block.splitlines():
        m = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        if m:
            fields[m.group(1)] = m.group(2).strip()
    return fields


def tool_names(value: str):
    return [t for t in re.split(r"[\s,]+", value) if t]


class Structure(unittest.TestCase):
    def test_manifests_parse(self):
        manifest = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())
        self.assertEqual(manifest["name"], "quorum")
        market = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text())
        entry = next(p for p in market["plugins"] if p["name"] == manifest["name"])  # names must match
        self.assertTrue(market.get("owner", {}).get("name"))
        self.assertEqual((REPO / entry["source"]).resolve(), ROOT.resolve())
        servers = json.loads((ROOT / ".mcp.json").read_text())["mcpServers"]
        self.assertIn("research", servers)
        self.assertTrue(servers["research"]["args"][0].startswith("${CLAUDE_PLUGIN_ROOT}/"))
        self.assertTrue((ROOT / servers["research"]["args"][0].replace("${CLAUDE_PLUGIN_ROOT}/", "")).is_file())

    def test_agents_are_well_formed_and_read_only(self):
        server_tools = {MCP_PREFIX + t["name"] for t in TOOLS}
        agents = sorted((ROOT / "agents").glob("*.md"))
        self.assertEqual(len(agents), 7)  # five panel members, the explainer and the paper writer
        for path in agents:
            fm = frontmatter(path)
            self.assertRegex(fm.get("name", ""), r"^[a-z][a-z0-9-]*$", path)
            self.assertTrue(fm.get("description"), path)
            self.assertIn(fm.get("model"), {"sonnet", "opus", "haiku"}, path)
            tools = tool_names(fm.get("tools", ""))
            self.assertTrue(tools, f"{path}: personas get an explicit tool list")
            for tool in tools:
                self.assertTrue(tool in BUILTIN_TOOLS or tool in server_tools, f"{path}: unknown tool {tool}")
                self.assertNotIn(tool, {"Write", "Edit", "Bash", "Agent"}, f"{path}: personas stay read-only")

    def test_skills_reference_only_real_tools_and_agents(self):
        server_tools = {MCP_PREFIX + t["name"] for t in TOOLS}
        agent_names = {frontmatter(p)["name"] for p in (ROOT / "agents").glob("*.md")}
        for path in (ROOT / "skills").glob("*/SKILL.md"):
            fm = frontmatter(path)
            self.assertTrue(fm.get("description"), path)
            self.assertEqual(fm.get("disable-model-invocation"), "true", f"{path}: runs only when the human types it")
            for tool in tool_names(fm.get("allowed-tools", "")):
                self.assertTrue(tool in BUILTIN_TOOLS or tool in server_tools, f"{path}: unknown tool {tool}")
            body = path.read_text()
            for name in re.findall(r"`quorum:([a-z-]+)`", body):
                self.assertIn(name, agent_names, f"{path}: refers to missing agent quorum:{name}")
            for tool in re.findall(r"`(\w+)`", body):
                if tool in {"record_decision", "save_experiment_prompt", "attach_results", "save_session", "get_session", "snapshot", "show_page", "annotate_session", "set_hypothesis", "set_reading_level", "get_level_texts", "save_level_texts", "metrics", "get_experiment_spec", "save_experiment_code", "open_app", "get_paper_inputs", "save_paper"}:
                    self.assertIn(MCP_PREFIX + tool, server_tools)


class Server(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        env = {**os.environ, "QUORUM_DATA_DIR": self.tmp.name, "CLAUDE_CONFIG_DIR": self.tmp.name + "/claude"}
        self.proc = subprocess.Popen([sys.executable, str(ROOT / "server" / "quorum_mcp.py")], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        self.n = 0
        init = self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}})
        self.assertEqual(init["result"]["protocolVersion"], "2025-06-18")
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        self.proc.stdin.flush()

    def tearDown(self):
        self.proc.stdin.close()
        self.proc.wait(timeout=10)
        self.proc.stdout.close()
        self.proc.stderr.close()
        self.tmp.cleanup()

    def rpc(self, method, params=None):
        self.n += 1
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}}) + "\n")
        self.proc.stdin.flush()
        return json.loads(self.proc.stdout.readline())

    def call(self, name, args):
        result = self.rpc("tools/call", {"name": name, "arguments": args})["result"]
        text = result["content"][0]["text"]
        return result["isError"], (json.loads(text) if text.lstrip().startswith(("{", "[")) else text)

    def test_protocol_basics(self):
        self.assertEqual(len(self.rpc("tools/list")["result"]["tools"]), len(TOOLS))
        self.assertEqual(self.rpc("ping")["result"], {})
        self.assertEqual(self.rpc("no/such")["error"]["code"], -32601)

    def test_full_session_lifecycle(self):
        err, _ = self.call("create_project", {"name": "demo", "description": "d", "domain_expertise": "e"})
        self.assertFalse(err)
        plan = {"applicable": True, "objective": "o", "benchmarks": [{"name": "GSM8K", "metric": "accuracy"}],
                "success_criteria": [{"outcome": "continue", "criterion": "beats noise"}],
                "conditions": [{"name": "Base", "role": "baseline"}, {"name": "Ours", "role": "treatment"}],
                "planned_comparisons": [{"treatment": "Ours", "baseline": "Base", "test": "McNemar"}]}
        record = {"question": "q", "recommendation": {"summary": "s"}, "benchmark_plan": plan, "decisions": ["injected"]}
        err, saved = self.call("save_session", {"project": "demo", "record": record})
        self.assertFalse(err)
        sid = saved["session_id"]
        err, session = self.call("get_session", {"project": "demo", "session_id": sid})
        self.assertEqual(session["decisions"], [], "decisions are owned by the server, not the model")

        err, decided = self.call("record_decision", {"project": "demo", "session_id": sid, "outcome": "s", "benchmark_plan": plan})
        self.assertIn("## Results contract (required)", decided["results_contract"])
        err, saved_prompt = self.call("save_experiment_prompt", {"project": "demo", "session_id": sid,
                                                                 "prompt_markdown": "# X\n\n## Results contract (required)\njunk"})
        self.assertEqual(saved_prompt["prompt"].count("## Results contract (required)"), 1)
        self.assertNotIn("junk", saved_prompt["prompt"])

        template = benchmark.extract_json(saved_prompt["prompt"])[0]
        for i, cell in enumerate(template["cells"]):
            cell.update(value=0.5 + 0.1 * i, ci_low=0.4, ci_high=0.8, n=100, seeds=[1, 2, 3])
        path = Path(self.tmp.name) / "results.json"
        path.write_text(json.dumps(template))
        err, attached = self.call("attach_results", {"project": "demo", "session_id": sid, "results_path": str(path)})
        self.assertTrue(attached["matched"])
        self.assertEqual(attached["coverage"], "2 of 2 planned cells filled")

        err, shown = self.call("show_page", {"project": "demo", "open": False})
        self.assertFalse(shown["opened"])
        self.assertIn("Approved by you", Path(shown["path"]).read_text())

        err, snap = self.call("snapshot", {"project": "demo", "session_id": sid})
        self.assertIn("results received", snap)
        err, project_snap = self.call("snapshot", {"project": "demo"})
        self.assertIn("Results ledger", project_snap)
        err, ctx = self.call("get_project_context", {"project": "demo"})
        self.assertTrue(ctx["decisions"][0]["results"])

    def test_approval_never_drops_parts_of_a_plan(self):
        self.call("create_project", {"name": "demo", "description": "d"})
        plan = {"applicable": True, "benchmarks": [{"name": "B", "size": "30"}], "conditions": [{"name": "A"}],
                "decision_criteria": ["stop if flat"]}
        _, saved = self.call("save_session", {"project": "demo", "record": {"question": "q", "benchmark_plan": plan}})
        self.assertTrue(saved["plan_problems"])
        err, message = self.call("record_decision", {"project": "demo", "session_id": saved["session_id"], "outcome": "o", "benchmark_plan": plan})
        self.assertTrue(err)
        self.assertIn("decision_criteria", message)

    def test_hypotheses_are_frozen_read_by_code_and_settled_by_the_human(self):
        self.call("create_project", {"name": "demo", "description": "d"})
        plan = {"applicable": True, "benchmarks": [{"name": "B", "metric": "accuracy"}], "success_criteria": ["c"],
                "conditions": [{"name": "Base", "role": "baseline"}, {"name": "Ours"}]}
        hyp = {"id": "H1", "gap": "g1", "statement": "Ours beats Base", "accept_if": "a", "reject_if": "r",
               "treatment": "Ours", "baseline": "Base", "min_difference": 0.05}
        graph = {"ideas": [{"id": "i1", "label": "Voting (PTQ)", "works": [1]}],
                 "gaps": [{"id": "g1", "label": "untested", "between": ["i1"]}], "hypotheses": [hyp]}
        record = {"question": "q", "plain_summary": "PTQ and W4A16", "benchmark_plan": plan, "knowledge_graph": graph,
                  "literature": {"works": [{"citation": ""}]}, "hypothesis_calls": {"H1": {"call": "accepted"}}}
        _, saved = self.call("save_session", {"project": "demo", "record": record})
        sid = saved["session_id"]
        self.assertEqual(saved["graph_problems"], [])
        self.assertIn("W4A16", saved["undefined_terms"])
        _, left = self.call("annotate_session", {"project": "demo", "session_id": sid,
                                                 "glossary": [{"term": "PTQ", "meaning": "m", "also": ["W4A16"]}]})
        self.assertEqual(left["undefined_terms"], [])
        _, session = self.call("get_session", {"project": "demo", "session_id": sid})
        self.assertEqual(session["hypothesis_calls"], {}, "a model's save can't make the human's call")

        self.call("record_decision", {"project": "demo", "session_id": sid, "outcome": "o", "benchmark_plan": plan})
        moved = {**graph, "hypotheses": [{**hyp, "min_difference": -1}]}
        self.call("annotate_session", {"project": "demo", "session_id": sid, "knowledge_graph": moved})
        cells = [{"benchmark": "B", "condition": c, "value": v, "ci_low": v - .01, "ci_high": v + .01} for c, v in (("Base", .5), ("Ours", .52))]
        _, attached = self.call("attach_results", {"project": "demo", "session_id": sid, "results_text": json.dumps({"cells": cells})})
        self.assertIn("**against**", attached["hypothesis_readings"], "read against the threshold fixed at approval")

        err, _ = self.call("set_hypothesis", {"project": "demo", "session_id": sid, "hypothesis_id": "H1", "call": "rejected", "reason": "too small"})
        self.assertFalse(err)
        _, shown = self.call("show_page", {"project": "demo", "open": False})
        html = Path(shown["path"]).read_text()
        for expected in ('class="graph"', "rejected by you", 'class="term"', 'id="glossary"', "script-src 'sha256-"):
            self.assertIn(expected, html)

    def _measured_session(self, abstract_ok=True):
        """A session with one verified paper, an approved plan and results where the treatment does not clearly win."""
        self.call("create_project", {"name": "demo", "description": "d"})
        plan = {"applicable": True, "benchmarks": [{"name": "B", "metric": "accuracy"}], "success_criteria": ["c"],
                "conditions": [{"name": "Base", "role": "baseline"}, {"name": "Ours"}]}
        hyp = {"id": "H1", "gap": "g1", "statement": "Ours beats Base", "accept_if": "a", "reject_if": "r",
               "treatment": "Ours", "baseline": "Base", "min_difference": 0.05}
        graph = {"ideas": [{"id": "i1", "label": "Voting", "works": [1]}], "gaps": [{"id": "g1", "label": "untested", "between": ["i1"]}], "hypotheses": [hyp]}
        work = {"citation": 'Wang, X. (2023). "Self-consistency improves reasoning" arXiv:2203.11171', "what_it_did": "votes", "link": "arXiv:2203.11171"}
        unverified = {"citation": 'Nobody (2020). "Made up paper"', "what_it_did": "x"}
        record = {"question": "Does voting help?", "benchmark_plan": plan, "knowledge_graph": graph, "literature": {"works": [work, unverified]}}
        _, saved = self.call("save_session", {"project": "demo", "record": record})
        sid = saved["session_id"]
        path = Path(self.tmp.name) / "demo" / "sessions" / f"{sid}.json"
        data = json.loads(path.read_text())
        data["literature"]["works"][0]["verified"] = True
        data["literature"]["works"][1]["verified"] = False
        path.write_text(json.dumps(data))
        self.call("record_decision", {"project": "demo", "session_id": sid, "outcome": "o", "benchmark_plan": plan})
        return sid

    def test_paper_needs_results_and_is_built_from_verified_papers_and_real_numbers(self):
        sid = self._measured_session()
        err, _ = self.call("get_paper_inputs", {"project": "demo", "session_id": sid})
        self.assertTrue(err, "no results, nothing to write up")
        cells = [{"benchmark": "B", "condition": c, "value": v, "ci_low": v - .01, "ci_high": v + .01, "n": 200} for c, v in (("Base", .5), ("Ours", .52))]
        _, attached = self.call("attach_results", {"project": "demo", "session_id": sid, "results_text": json.dumps({"cells": cells}), "note": "seed 2 crashed"})
        self.assertEqual(attached["note_from_researcher"], "seed 2 crashed")
        err, material = self.call("get_paper_inputs", {"project": "demo", "session_id": sid})
        self.assertFalse(err)
        self.assertEqual([p["key"] for p in material["papers_you_may_cite"]], ["wang2023self"], "an unverified paper can't be cited")
        self.assertEqual(material["hypotheses"][0]["code_reading"], "against")
        self.assertEqual(material["researcher_notes_on_run"], "seed 2 crashed", "the researcher's own account of the run reaches the writer")

        prose = "This paragraph has enough words in it to count as a real section of the paper."
        good = {k: prose for k, _ in paper.SECTIONS}
        good["abstract"] = "We found no clear gain: 0.52 against 0.5 on B, building on [@wang2023self]. " + prose
        err, saved = self.call("save_paper", {"project": "demo", "session_id": sid, "title": "A null result", "sections": good})
        self.assertFalse(err)
        self.assertEqual(saved["paper_problems"], [])
        folder = Path(saved["folder"])
        import zipfile
        self.assertTrue({"main.tex", "references.bib", "tables/results.tex", "sections/abstract.tex"} <= set(zipfile.ZipFile(saved["zip"]).namelist()))
        self.assertIn("0.52", (folder / "tables" / "results.tex").read_text(), "the table comes from the results file")
        self.assertIn("wang2023self", (folder / "references.bib").read_text())
        self.assertNotIn("nobody", (folder / "references.bib").read_text().lower())

        bad = {**good, "abstract": "Our method improves accuracy to 0.77 and beats everything [@invented2024]. " + prose,
               "method": "Use \\input{/etc/passwd} and $x$ with 100% of_it. " + prose}
        err, saved = self.call("save_paper", {"project": "demo", "session_id": sid, "title": "T", "sections": bad})
        text = " ".join(saved["paper_problems"])
        self.assertIn("0.77", text, "a number that isn't in the results is caught")
        self.assertIn("invented2024", text, "a citation that isn't a verified paper is caught")
        self.assertIn("improves", text, "an improvement claimed when every reading is against")
        self.assertEqual(saved["version"], 2)
        method = (Path(saved["folder"]) / "sections" / "method.tex").read_text()
        self.assertNotIn("\\input{/etc", method, "nothing the model writes can run a LaTeX command")
        self.assertIn("\\textbackslash{}input", method)
        self.assertIn("citation needed", (Path(saved["folder"]) / "sections" / "abstract.tex").read_text())
        for f in Path(saved["folder"]).rglob("*.tex"):
            t = f.read_text()
            self.assertEqual(t.count("{") - t.count("\\{"), t.count("}") - t.count("\\}"), f"{f.name}: braces balance")

    def test_a_part_saved_later_keeps_the_parts_saved_before(self):
        self.call("create_project", {"name": "demo", "description": "d"})
        _, first = self.call("save_session", {"project": "demo", "record": {"question": "q", "literature": {"landscape": "L", "works": []}}})
        sid = first["session_id"]
        _, second = self.call("save_session", {"project": "demo", "session_id": sid, "record": {"question": "q", "rounds": [{"n": 1, "takes": [], "discussion": []}]}})
        _, third = self.call("save_session", {"project": "demo", "session_id": sid, "record": {"question": "q", "benchmark_plan": {"applicable": False, "why_not": "w"}}})
        _, got = self.call("get_session", {"project": "demo", "session_id": sid})
        self.assertEqual(got["literature"]["landscape"], "L")
        self.assertEqual(len(got["rounds"]), 1)
        self.assertFalse(got["benchmark_plan"]["applicable"])

    def test_every_paper_on_the_map_is_a_safe_link(self):
        works = [{"citation": 'A, B (2025). "One"', "link": "arXiv:2504.04823"},
                 {"citation": "C et al. 2024. Two", "link": "javascript:alert(1)"},
                 {"citation": "D 2023. Three", "link": ""}]
        html = mapview.build({"question": "q", "literature": {"works": works}, "knowledge_graph": {
            "ideas": [{"id": "i1", "label": "Topic", "detail": "short", "works": [1, 2]}]}}, lambda h: ("", ""))
        drawing = html.split("<svg")[1].split("</svg>")[0]
        self.assertEqual(drawing.count("<a href="), 3, "attached and unattached papers alike")
        self.assertIn('href="https://arxiv.org/abs/2504.04823"', drawing)
        self.assertNotIn("javascript:", html)
        self.assertEqual(mapview.paper_url(works[2])[1], "search")
        self.assertNotIn("<rect", drawing)

    def test_numbers_are_checked_against_the_paper_not_taken_on_trust(self):
        paper = "On MATH-500, loop rescue improves Qwen3-8B accuracy from 17.2% to 74.2%, while planning helps."
        quote = "loop rescue improves Qwen3-8B accuracy from 17.2% to 74.2%"
        self.assertEqual(evidence.judge(paper, 74.2, quote)["status"], "quoted")
        self.assertEqual(evidence.judge(paper, 74.2, "loop rescue reaches a remarkable 74.2% accuracy")["status"], "present")
        self.assertEqual(evidence.judge(paper, 84.2, quote.replace("74", "84"))["status"], "absent")
        self.assertEqual(evidence.judge(paper, 4.2, quote)["status"], "absent", "not a piece of a longer number")
        record = {"literature": {"works": [{"citation": "A (2026). T", "link": "arXiv:2606.02011"}]}, "reported_results": [
            {"id": "R1", "work": 1, "benchmark": "B", "metric": "acc", "value": 84.2, "quote": quote, "check": {"status": "quoted"}}]}
        with tempfile.TemporaryDirectory() as tmp:
            old, os.environ["QUORUM_DATA_DIR"] = os.environ.get("QUORUM_DATA_DIR"), tmp
            try:
                evidence.check_numbers(record, fetch=lambda ident: paper)
            finally:
                os.environ.pop("QUORUM_DATA_DIR") if old is None else os.environ.update(QUORUM_DATA_DIR=old)
        self.assertEqual(record["reported_results"][0]["check"]["status"], "absent", "the model's own 'quoted' is overwritten")

    def test_bars_are_computed_by_code(self):
        record = {"reported_results": [{"id": "R1", "work": 1, "benchmark": "B", "metric": "acc", "unit": "%", "value": 17.2}],
                  "targets": [{"id": "T1", "benchmark": "B", "metric": "acc", "unit": "%", "level": "worthwhile", "rule": "close_gap",
                               "from": "R1", "to": "own:bf16", "fraction": 0.5, "why": "w"}]}
        pending = evidence.charts(record)[0]["targets"][0]
        self.assertIsNone(pending["value"], "no number until the measurement exists")
        self.assertEqual(pending["unconfirmed"], ["R1"])
        record["decisions"] = [{"results": [{"parsed": {"cells": [{"benchmark": "B", "condition": "bf16", "metric": "acc", "value": 0.8}]}}]}]
        chart = evidence.charts(record)[0]
        self.assertAlmostEqual(chart["targets"][0]["value"], 48.6)  # half of the way from 17.2 to 80
        self.assertEqual([r["value"] for r in chart["rows"] if r["mine"]], [80.0])
        html = page.session_html({**record, "benchmark_plan": {"applicable": True}, "glossary": [
            {"term": "BF16", "meaning": "m", "category": "models"}, {"term": "zzz", "meaning": "m"}]})
        self.assertIn('class="plot"', html)
        self.assertLess(html.index(">Models "), html.index(">Other "))

    def test_every_panel_member_has_their_own_face(self):
        from xml.etree import ElementTree
        ElementTree.fromstring(avatars.SPRITE)  # the drawings are well-formed
        self.assertEqual(len(set(avatars.FACES.values())), len(avatars.FACES))
        html = page.session_html({"question": "q", "rounds": [{"n": 1, "takes": [{"persona": "Flint (critic)"}],
                                  "discussion": [{"persona": "Nobody", "text": "t"}]}]})
        self.assertIn("quill", avatars.FACES)
        for who in ("lexi", "sage", "flint", "tinker", "verity", "orchestrator"):
            self.assertIn(f'<use href="#av-{who}"/>', html)
        self.assertIn('class="av initial">N<', html)

    def test_reading_levels_keep_the_original_and_its_numbers(self):
        self.call("create_project", {"name": "demo", "description": "d"})
        record = {"question": "q", "rounds": [{"n": 1, "takes": [{"persona": "Sage", "position": "W4 loses 5 points."}],
                  "discussion": [{"persona": "Flint", "text": "BF16 loops."}]}]}
        _, saved = self.call("save_session", {"project": "demo", "record": record})
        ref = {"project": "demo", "session_id": saved["session_id"]}
        _, todo = self.call("get_level_texts", {**ref, "level": "newcomer"})
        self.assertEqual(set(todo["texts"]), {"r1.take0.position", "r1.turn0"})
        _, report = self.call("save_level_texts", {**ref, "level": "newcomer", "texts": {
            "r1.take0.position": "The 4-bit model, W4, scores 5 points lower.", "r1.turn0": "The full model repeats itself 90 times."}})
        self.assertEqual(report["saved"], 1)
        self.assertIn("90", report["rejected"]["r1.turn0"])
        self.call("set_reading_level", {"project": "demo", "level": "newcomer"})
        _, shown = self.call("show_page", {"project": "demo", "open": False})
        html = Path(shown["path"]).read_text()
        self.assertIn('id="lv-newcomer" checked', html)
        self.assertIn("The 4-bit model", html)
        self.assertIn("W4 loses 5 points.", html, "the panel's own words are still there")
        self.assertIn('<a href="#r1"><i></i>Round 1</a>', html)
        self.assertNotIn('href="#gl-', html)

        record["rounds"][0]["takes"][0]["position"] = "W3 loses 9 points."
        self.call("save_session", {**ref, "record": record})
        _, todo = self.call("get_level_texts", {**ref, "level": "newcomer"})
        self.assertIn("r1.take0.position", todo["texts"], "a changed original needs a new rewrite")

    def test_metrics_count_runs_once_and_never_read_other_agents(self):
        self.call("create_project", {"name": "demo", "description": "d"})
        _, saved = self.call("save_session", {"project": "demo", "record": {"question": "q", "literature": {"works": []}}})
        self.call("get_session", {"project": "demo", "session_id": "nope0000"})
        logs = Path(self.tmp.name) / "claude" / "projects" / "x" / "chat1" / "subagents"
        logs.mkdir(parents=True)
        (logs.parent.parent / "chat1.jsonl").write_text(json.dumps({"type": "user", "message": saved["session_id"]}))
        usage = {"input_tokens": 10, "cache_creation_input_tokens": 100, "cache_read_input_tokens": 1000, "output_tokens": 500}
        row = {"type": "assistant", "timestamp": "2026-01-01T00:00:00Z", "message": {"id": "m1", "model": "x", "usage": usage,
               "content": [{"type": "tool_use", "id": "t1", "name": "WebSearch"}], "secret": "SECRET TEXT"}}
        later = {**row, "timestamp": "2026-01-01T00:01:00Z"}
        for name, kind in (("agent-a", "quorum:critic"), ("agent-b", "general-purpose")):
            (logs / f"{name}.meta.json").write_text(json.dumps({"agentType": kind}))
            (logs / f"{name}.jsonl").write_text(json.dumps(row) + "\n" + json.dumps(later) + "\n")
        err, report = self.call("metrics", {"open": False})
        self.assertFalse(err)
        self.assertIn("| Flint | x | 1 | 110 | 1.0k | 500 | 1.0 | 1 | 0 |", report)
        self.assertIn("1 of", report.split("## Needs attention")[1])
        kept = (Path(self.tmp.name) / ".metrics" / "runs.jsonl").read_text()
        self.assertIn(saved["session_id"], kept)
        for path in (Path(self.tmp.name) / ".metrics").iterdir():
            self.assertNotIn("SECRET", path.read_text())

    def test_experiment_code_checkpoints_resumes_and_feeds_results_back(self):
        self.call("create_project", {"name": "demo", "description": "d"})
        plan = {"applicable": True, "benchmarks": [{"name": "B", "metric": "accuracy"}], "success_criteria": ["c"],
                "conditions": [{"name": "Base", "role": "baseline"}, {"name": "Ours"}, {"name": "Opt"}],
                "compute_axis": ["tokens"], "planned_comparisons": [{"treatment": "Ours", "baseline": "Base", "test": "t"}]}
        _, saved = self.call("save_session", {"project": "demo", "record": {"question": "q", "benchmark_plan": plan}})
        ref = {"project": "demo", "session_id": saved["session_id"]}
        code = ("import sys\nfrom quorum_run import Run\nSMOKE = '--smoke' in sys.argv\nrun = Run(smoke=SMOKE)\n"
                "new = 0\nfor condition, right in (('Base', 2), ('Ours', 6)):\n    for i in range(2 if SMOKE else 8):\n"
                "        if not run.done('B', condition, i, 0):\n            run.record('B', condition, i, i < right, compute={'tokens': 10})\n            new += 1\n"
                "run.skip('Opt', 'no kernel')\nrun.finish()\nprint('new', new)\n")
        args = {**ref, "format": "script", "compute": "one laptop", "files": [{"name": "experiment.py", "content": code}]}
        self.assertTrue(self.call("save_experiment_code", args)[0], "no code before the human approves")
        self.call("record_decision", {**ref, "outcome": "o", "benchmark_plan": plan})
        self.assertTrue(self.call("save_experiment_code", {**args, "compute": " "})[0], "compute must come from the human")
        err, message = self.call("save_experiment_code", {**args, "files": [{"name": "experiment.py", "content": "def (:"}]})
        self.assertIn("Nothing was saved", message)
        self.assertTrue(self.call("save_experiment_code", {**args, "files": [{"name": "../x.py", "content": "1"}]})[0])
        err, out = self.call("save_experiment_code", args)
        self.assertFalse(err, out)
        folder = Path(out["folder"])

        def run(*extra):  # the generated helper with this test's own tiny experiment
            return subprocess.run([sys.executable, "experiment.py", *extra], cwd=folder, capture_output=True, text=True, check=True).stdout

        run("--smoke")
        self.assertFalse((folder / "results").exists(), "a smoke run never touches real results")
        self.assertIn("new 16", run())
        with open(folder / "results" / "checkpoint.jsonl", "a") as f:
            f.write('{"cut off')
        self.assertIn("new 0", run(), "a restart redoes nothing")
        err, attached = self.call("attach_results", {**ref, "results_path": str(folder / "results" / "results.json")})
        self.assertTrue(attached["matched"], attached)
        self.assertIn("no kernel", attached["results_table"])
        cells = {c["condition"]: c for c in json.loads((folder / "results" / "results.json").read_text())["cells"]}
        self.assertEqual((cells["Base"]["value"], cells["Ours"]["value"], cells["Ours"]["n"], cells["Ours"]["compute"]["tokens"]), (0.25, 0.75, 8, 10))

        err, again = self.call("save_experiment_code", {**args, "format": "notebook", "files": [{"name": "experiment.py", "content":
                     "# %% [markdown]\n# Title\n# %%\n!pip list\nSMOKE = True  # smoke\nfrom quorum_run import Run\nr = Run(smoke=SMOKE)\nr.done('B','Base',1)\n# %%\nr.record('B','Base',1,1)\nr.finish()\n"}]})
        self.assertFalse(err, again)
        book = json.loads((folder / "experiment.ipynb").read_text())
        self.assertEqual([c["cell_type"] for c in book["cells"]], ["markdown", "code", "code"])
        self.assertTrue(list(folder.glob("previous-*/experiment.py")), "earlier code is kept")
        self.assertTrue((folder / "results" / "results.json").exists())

    def test_open_app_starts_one_private_server(self):
        import http.client
        err, out = self.call("open_app", {"open": False})
        self.assertFalse(err, out)
        pid = json.loads((Path(self.tmp.name) / ".web" / "server.json").read_text())["pid"]
        try:
            self.assertEqual(self.call("open_app", {"open": False})[1]["link"], out["link"], "a second call reuses the first")
            host, query = out["link"].split("//")[1].split("/?")
            conn = http.client.HTTPConnection(host)
            conn.request("GET", "/?" + query)
            self.assertEqual(conn.getresponse().status, 302)
            conn = http.client.HTTPConnection(host)
            conn.request("GET", "/api/home")
            self.assertEqual(conn.getresponse().status, 401, "no link, no access")
        finally:
            os.kill(pid, 15)

    def test_reading_is_conservative(self):
        plan = {"applicable": True, "benchmarks": [{"name": "B"}]}
        h = {"treatment": "T", "baseline": "A", "min_difference": 0.05}
        read = lambda *cells: knowledge.read_hypothesis(h, plan, {"cells": list(cells)})["verdict"]
        cell = lambda c, v, w: {"benchmark": "B", "condition": c, "value": v, "ci_low": v - w, "ci_high": v + w}
        self.assertEqual(read(cell("A", .5, .01), cell("T", .6, .01)), "supports")
        self.assertEqual(read(cell("A", .5, .1), cell("T", .6, .1)), "unclear")
        self.assertEqual(read(cell("A", .5, .01), cell("T", .5, .01)), "against")
        self.assertEqual(read(cell("A", 50, 1), cell("T", 60, 1)), "unclear", "units may differ")
        self.assertEqual(read(cell("A", .5, .01)), "no data")

    def test_page_escapes_record_text(self):
        html = page.session_html({"question": "<script>x</script>", "rounds": [{"n": 1, "discussion": [
            {"persona": "<img>", "text": 'see https://a.test/"onmouseover="x and arXiv:2504.04823.'}]}]})
        self.assertNotIn("<script>x", html)
        self.assertEqual(html.count("<script>"), 1, "only the fixed script")
        self.assertNotIn("<img>", html)
        self.assertNotIn('"onmouseover', html)
        self.assertIn('href="https://arxiv.org/abs/2504.04823"', html)

    def test_bad_inputs_are_tool_errors(self):
        self.assertTrue(self.call("create_project", {"name": "bad name", "description": "x"})[0])
        self.call("create_project", {"name": "demo", "description": "d"})
        self.assertTrue(self.call("get_session", {"project": "demo", "session_id": "../../x"})[0])
        self.assertTrue(self.call("attach_results", {"project": "demo", "session_id": "abcdefgh", "results_path": "/no/file"})[0])

    @unittest.skipUnless(NETWORK, "set QUORUM_TEST_NETWORK=1 to check citations against OpenAlex and arXiv")
    def test_citations_verified_by_code(self):
        err, out = self.call("verify_citations", {"citations": [
            'Vaswani et al. (2017). "Attention Is All You Need"',
            'Made Up et al. (2026). "Quantum Banana Routing for Reasoning Under Compression"']})
        self.assertTrue(out[0]["verified"])
        self.assertFalse(out[1]["verified"])
        # arXiv's API is sometimes unreachable; then the lookup is honestly "incomplete", never "found".
        self.assertTrue(out[1]["checked"] or "incomplete" in out[1].get("note", ""))


if __name__ == "__main__":
    unittest.main()
