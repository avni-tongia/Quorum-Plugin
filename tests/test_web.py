"""The browser app, against a scripted stand-in for Claude Code (tests/fake_claude.py).
These show the app drives a session end to end, shows each helper's work, never approves on
its own and keeps strangers out. They can't show that the real Claude Code does the same."""

import http.client
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "plugins" / "quorum" / "server"))
FAKE = str(REPO / "tests" / "fake_claude.py")


class WebApp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["QUORUM_DATA_DIR"] = self.tmp.name
        from core import store, webapp
        self.store, self.webapp = store, webapp
        self.app = webapp.App(binary=FAKE)
        self.server, self.port = webapp.serve(self.app, 18765)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.cookie = f"qt={self.app.token}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        os.environ.pop("QUORUM_DATA_DIR")
        self.tmp.cleanup()

    def call(self, method, path, body=None, headers=None, cookie=True):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        h = {"Host": f"127.0.0.1:{self.port}", **(headers or {})}
        if cookie:
            h["Cookie"] = self.cookie
        if body is not None:
            h["Content-Type"] = "application/json"
        conn.request(method, path, json.dumps(body) if body is not None else None, h)
        r = conn.getresponse()
        data = r.read()
        return r.status, (json.loads(data) if r.getheader("Content-Type", "").startswith("application/json") else data), r

    def wait_for(self, rid, waiting):
        for _ in range(300):
            _, v, _ = self.call("GET", f"/api/run/{rid}")
            if v["meta"]["status"] != "running" and (not waiting or v["meta"]["waiting"] == waiting):
                return v
            time.sleep(0.05)
        self.fail(f"never reached {waiting}: {v['meta']}")

    def test_names_renames_and_trashes_projects_and_questions(self):
        _, started, _ = self.call("POST", "/api/start", {"project": "demo", "description": "About x", "question": "How do you stop mode collapse in fine-tuned question generators?"})
        sid = self.wait_for(started["run"], "checkpoint")["meta"]["session"]
        self.store.save_session("demo", {"question": "How do you stop mode collapse in fine-tuned question generators?"}, sid)  # the fake doesn't write it
        self.assertEqual(self.webapp.short_title("How do you stop mode collapse in fine-tuned question generators?"), "Stop mode collapse in fine-tuned question…")
        for _ in range(100):  # the fake can't write titles, so the quick one is kept and the work ends
            _, home, _ = self.call("GET", "/api/home")
            if not home["titling"]:
                break
            time.sleep(0.05)
        self.assertEqual(home["projects"][0]["sessions"][0]["title"], "Stop mode collapse in fine-tuned question…")
        self.assertEqual(self.call("POST", "/api/rename", {"project": "demo", "session": sid, "name": "Mode collapse"})[0], 200)
        self.assertEqual(self.call("GET", "/api/home")[1]["projects"][0]["sessions"][0]["title"], "Mode collapse")
        self.assertEqual(self.call("POST", "/api/rename", {"project": "demo", "name": "bad name!"})[0], 400)
        self.assertEqual(self.call("POST", "/api/rename", {"project": "demo", "name": "renamed"})[0], 200)
        home = self.call("GET", "/api/home")[1]
        self.assertEqual([p["name"] for p in home["projects"]], ["renamed"])
        self.assertEqual(home["runs"][0]["project"], "renamed")
        self.assertEqual(self.store.load_session("renamed", sid)["title"], "Mode collapse")
        self.assertEqual(self.call("POST", "/api/delete", {"project": "renamed", "session": sid})[0], 200)
        home = self.call("GET", "/api/home")[1]
        self.assertEqual((home["projects"][0]["sessions"], home["runs"]), ([], []))
        self.assertTrue(list((Path(self.tmp.name) / ".trash").glob(f"*-renamed-{sid}/{sid}.json")), "a deleted question can be got back")
        self.assertEqual(self.call("POST", "/api/delete", {"project": "renamed"})[0], 200)
        self.assertEqual(self.call("GET", "/api/home")[1]["projects"], [])

    def test_keeps_strangers_out(self):
        self.assertEqual(self.call("GET", "/api/home", cookie=False)[0], 401)
        status, _, r = self.call("GET", f"/?t={self.app.token}", cookie=False)
        self.assertEqual(status, 302)
        self.assertIn("HttpOnly", r.getheader("Set-Cookie"))
        self.assertEqual(self.call("GET", "/api/home", headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.call("POST", "/api/start", {}, {"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.call("POST", "/api/start", {}, cookie=False)[0], 401)

    def test_runs_a_session_end_to_end_and_waits_for_the_human(self):
        status, started, _ = self.call("POST", "/api/start", {"project": "demo", "description": "About x", "question": "Does it work?",
                                                               "notes": "my notes", "level": "newcomer"})
        self.assertEqual(status, 200, started)
        rid = started["run"]
        v = self.wait_for(rid, "checkpoint")
        kinds = [e["k"] for e in v["events"]]
        stages = [e["stage"] for e in v["events"] if e["k"] == "agent" and e["state"] == "start"]
        self.assertEqual([s for i, s in enumerate(stages) if i == 0 or s != stages[i - 1]],
                         ["literature", "takes", "discussion", "checks", "plan"])
        self.assertTrue(any(e["k"] == "activity" and e["text"].startswith("searching") for e in v["events"]))
        self.assertIn("saved", kinds)
        drawn = [e for e in v["events"] if e["k"] == "map"]
        self.assertEqual(len(drawn), 1, "the literature map is drawn as soon as Lexi finishes")
        self.assertEqual((drawn[0]["papers"], drawn[0]["topics"]), (2, 2))
        self.assertIn('class="graph"', drawn[0]["html"])
        self.assertIn("https://arxiv.org/abs/2501.00001", drawn[0]["html"])
        self.assertEqual(v["meta"]["session"], "abc12345")
        said = " ".join(e["text"] for e in v["events"] if e["k"] == "agent" and e["state"] == "done")
        for log in ("Subagent hand-back", "agentId", "<usage>"):
            self.assertNotIn(log, said, "Claude Code's own wrapping never reaches the page")
        self.assertNotIn("approved", kinds, "nothing is approved until the human says so")
        self.assertEqual(self.store.load_project("demo")["reading_level"], "newcomer")
        self.assertTrue(list((Path(self.tmp.name) / "demo" / "notes").glob("*-notes.md")))

        self.call("POST", "/api/reply", {"run": rid, "text": "approve"})
        v = self.wait_for(rid, "code_questions")
        self.assertIn("approved", [e["k"] for e in v["events"]])
        self.call("POST", "/api/reply", {"run": rid, "text": "Format: a Python script. Compute: one laptop."})
        v = self.wait_for(rid, "results")
        self.assertTrue(any(e["k"] == "code" for e in v["events"]))
        self.assertEqual(self.call("POST", "/api/results", {"run": rid, "text": ""})[0], 400)
        self.assertEqual(self.call("POST", "/api/results", {"run": rid, "filename": "../r.json", "text": "{}", "note": "seed 2 crashed, ignore it"})[0], 200)
        back = self.wait_for(rid, "checkpoint")
        sent = [e["text"] for e in back["events"] if e["k"] == "you" and e["text"].startswith("/quorum:results")]
        self.assertTrue(sent and sent[-1].endswith("seed 2 crashed, ignore it"), "the note travels with the results")
        self.assertEqual(len(list((Path(self.tmp.name) / "demo" / "results-inbox").glob("*_r.json"))), 1, "the name can't escape its folder")
        self.assertEqual(self.call("GET", f"/api/run/{rid}?after={v['next']}")[1]["events"][0]["k"], "you")
        # the results came back and the hypothesis failed: send-back is offered, and the paper can be asked for
        v = self.call("GET", f"/api/run/{rid}")[1]
        self.assertIn("results_in", [e["k"] for e in v["events"]])
        self.assertEqual(self.call("POST", "/api/paper", {"run": rid, "text": "workshop length"})[0], 200)
        v = self.wait_for(rid, "paper")
        made = [e for e in v["events"] if e["k"] == "paper"]
        self.assertEqual(len(made), 1)
        self.assertEqual(made[0]["title"], "A negative result")
        self.assertIn("0.77", made[0]["problems"][0])
        self.assertEqual(self.call("GET", "/p/demo/abc12345/paper.zip")[0], 400, "no zip until one is built")
        zipped = Path(self.tmp.name) / "demo" / "paper" / "abc12345"
        zipped.mkdir(parents=True)
        (zipped / "paper.zip").write_bytes(b"PK")
        status, data, resp = self.call("GET", "/p/demo/abc12345/paper.zip")
        self.assertEqual((status, data), (200, b"PK"))
        self.assertIn("attachment", resp.getheader("Content-Disposition"))
        self.assertEqual(self.call("GET", "/p/..%2Fx/abc12345/paper.zip")[0], 400)


    def test_one_part_can_be_run_alone_and_more_added_later(self):
        status, started, _ = self.call("POST", "/api/start", {"project": "solo", "description": "About x", "question": "Which method?", "stage": "literature"})
        self.assertEqual(status, 200, started)
        rid = started["run"]
        v = self.wait_for(rid, "part_done")
        self.assertEqual(v["meta"]["scope"], "literature")
        self.assertEqual([e["state"] for e in v["events"] if e["k"] == "agent" and e["state"] == "start"], ["start"], "only Lexi worked")
        self.assertIn("map", [e["k"] for e in v["events"]])
        self.assertTrue(next(e for e in v["events"] if e["k"] == "you")["text"].startswith("/quorum:literature solo Which method?"))
        self.assertEqual(self.call("POST", "/api/stage", {"run": rid, "part": "nonsense"})[0], 400)
        self.assertEqual(self.call("POST", "/api/stage", {"run": rid, "part": "discuss"})[0], 200)
        v = self.wait_for(rid, "part_done")
        self.assertEqual(v["meta"]["scope"], "discuss")
        self.assertEqual(self.call("POST", "/api/stage", {"run": rid, "part": "discuss", "text": "Flint, be harder on the sample size"})[0], 200)
        v = self.wait_for(rid, "part_done")
        asked = [e["text"] for e in v["events"] if e["k"] == "you"]
        self.assertTrue(asked[-1].startswith("/quorum:discuss solo") and asked[-1].endswith("Flint, be harder on the sample size"), "a send-back carries the comments")
        stages = {e["stage"] for e in v["events"] if e["k"] == "agent" and e["state"] == "start"}
        self.assertEqual(stages, {"literature", "takes", "discussion"})
        self.assertEqual(self.call("POST", "/api/start", {"project": "solo", "question": "q", "stage": "everything"})[0], 400)

    def test_asks_for_a_sign_in_when_claude_is_logged_out(self):
        os.environ["FAKE_AUTH_FAIL"] = "1"
        try:
            rid = self.call("POST", "/api/start", {"project": "demo", "description": "x", "question": "q"})[1]["run"]
            v = self.wait_for(rid, "")
        finally:
            del os.environ["FAKE_AUTH_FAIL"]
        self.assertEqual(v["meta"]["status"], "error")
        self.assertIn("auth login", [e for e in v["events"] if e["k"] == "error"][0]["text"])

    def test_checks_input_and_serves_session_pages(self):
        self.assertEqual(self.call("POST", "/api/start", {"project": "bad name", "question": "q"})[0], 400)
        self.assertEqual(self.call("POST", "/api/start", {"project": "new", "question": "q"})[0], 400, "a new project needs a description")
        self.assertEqual(self.call("GET", "/api/run/nope")[0], 400)
        self.store.create_project("p", "d")
        sid = self.store.save_session("p", {"question": "Q?"})["id"]
        status, page, r = self.call("GET", f"/s/p/{sid}")
        self.assertEqual(status, 200)
        self.assertIn(b"Quorum</a>", page)
        self.assertEqual(r.getheader("Content-Security-Policy"), "frame-ancestors 'none'", "a session page keeps its own policy")
        self.store.save_session("p", {"question": "Q?", "recommendation": {"summary": "Do x."}}, sid)
        saved = self.call("GET", f"/s/p/{sid}")[1].decode()
        self.assertIn('<a href="#call">', saved, "your call is in the left rail")
        self.assertIn('<details class="sec" open>', saved, "sections fold")
        self.assertIn("Reply in the Claude session", saved)
        self.app.runs["abcdefabcd"] = self.webapp.Run(Path(self.tmp.name), {"id": "abcdefabcd", "project": "p", "session": sid, "updated": 1})
        saved = self.call("GET", f"/s/p/{sid}")[1].decode()
        self.assertIn('<div id="act" data-run="abcdefabcd">', saved, "with a run behind it, the answer box is on this page")
        self.assertIn("<script src=/app.js>", saved)
        self.assertIn("connect-src 'self'", saved)
        self.assertNotIn("Reply in the Claude session", saved)
        self.assertNotIn("app.js", self.store.session_page("p", sid).read_text(), "the saved file stays self-contained")
        self.assertIn(b"#act", self.call("GET", "/answer.css")[1])
        del self.app.runs["abcdefabcd"]
        self.assertEqual(self.call("GET", "/s/p/../../x")[0] in (400, 404), True)
        self.assertIn(b"svg", self.call("GET", "/avatars.svg")[1])
        self.assertIn("Content-Security-Policy", dict(self.call("GET", "/")[2].getheaders()))


class NoOpen(unittest.TestCase):
    def test_the_browser_app_stops_pages_opening_by_themselves(self):
        from quorum_mcp import _open_in_browser
        os.environ["QUORUM_NO_OPEN"] = "1"
        try:
            self.assertFalse(_open_in_browser("/nowhere.html"))
        finally:
            del os.environ["QUORUM_NO_OPEN"]


class ReportText(unittest.TestCase):
    def test_only_the_helpers_own_words_are_kept(self):
        from core.webapp import report_text
        self.assertEqual(report_text("Async agent launched successfully. (internal metadata)\nagentId: a1"), "")
        wrapped = ("[Subagent hand-back] Model output. The report follows:\n  POSITION: yes\n  - one\n    - nested\n"
                   "agentId: a0e (use SendMessage with to: 'a0e', summary: 'x' to continue this agent)\n<usage>subagent_tokens: 6\ntool_uses: 0</usage>")
        self.assertEqual(report_text(wrapped), "POSITION: yes\n- one\n  - nested")
        self.assertEqual(report_text("  an indented line\nagentId is a column"), "  an indented line\nagentId is a column")


class WaitingKind(unittest.TestCase):
    def test_a_saved_undecided_session_is_a_checkpoint_whatever_the_wording(self):
        from core.webapp import waiting_kind
        self.assertEqual(waiting_kind("Here is the recommendation.", False, True), "checkpoint")
        self.assertEqual(waiting_kind("Reply approve.", False, False), "message")
        self.assertEqual(waiting_kind("Before I write the code: format?", False, True), "code_questions")
        self.assertEqual(waiting_kind("Code saved.", True, False), "results")
        self.assertEqual(waiting_kind("Mapped.", False, True, False, "literature"), "part_done", "a part run alone has nothing to approve")
        self.assertEqual(waiting_kind("Plan saved.", False, True, False, "benchmark"), "checkpoint")
        self.assertEqual(waiting_kind("Draft saved. Your call.", True, True, True), "paper")

if __name__ == "__main__":
    unittest.main()
