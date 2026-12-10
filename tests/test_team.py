import os
import tempfile
import unittest
from pathlib import Path

os.environ["AVENGERS_MOCK_DELAY"] = "0"

from avengers.agent import run_hero
from avengers.heroes import ROSTER
from avengers.leader import ASSIGN_TOOL, Commander
from avengers.llm import MockBackend, MockResponse
from avengers.memory import MemoryStore


class ScriptedBackend:
    """Replays a fixed list of responses and records every request."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def call(self, **kw):
        self.calls.append(kw)
        return self.responses.pop(0)


class TeamTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.mem = MemoryStore(Path(self.tmp.name) / "m.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_full_mock_mission(self):
        events = []
        cmd = Commander(mock=True, memory=self.mem, on_event=events.append,
                        missions_dir=Path(self.tmp.name) / "missions")
        final = cmd.run("Pick a database")
        self.assertIn("Mission complete", final)
        kinds = [e["type"] for e in events]
        self.assertEqual(kinds[0], "mission_start")
        self.assertEqual(kinds[-1], "final")
        reported = {e["agent"] for e in events if e["type"] == "report"}
        self.assertEqual(reported, {"archivist", "scout", "oracle", "scribe", "sentinel"})
        self.assertIn("concise briefs", self.mem.search("concise briefs"))
        self.assertTrue(cmd.saved_path.exists())

    def test_parallel_results_return_in_one_message(self):
        backend = MockBackend(delay=0)
        cmd = Commander(mock=True, memory=self.mem, missions_dir=None)
        cmd.backend = backend
        seen = []
        orig = backend.call

        def spy(**kw):
            seen.append([dict(m) for m in kw["messages"]])
            return orig(**kw)

        backend.call = spy
        cmd.run("x")
        leader_turn2 = next(m for m in seen if len(m) == 3 and m[0]["content"] == "x")
        self.assertEqual(len(leader_turn2[2]["content"]), 3)  # 3 tool_results, one user message

    def test_unknown_hero_is_error_result(self):
        cmd = Commander(mock=True, memory=self.mem, missions_dir=None)
        res = cmd._dispatch({"type": "tool_use", "id": "t1", "input": {"hero": "thor", "brief": "x"}})
        self.assertTrue(res["is_error"])

    def test_hero_handles_pause_turn_and_container(self):
        backend = ScriptedBackend([
            {"content": [{"type": "server_tool_use", "name": "code_execution", "input": {}}],
             "stop_reason": "pause_turn", "container": {"id": "cnt_1"}, "usage": None},
            MockResponse([{"type": "text", "text": "done"}], "end_turn"),
        ])
        report, _ = run_hero(ROSTER["forge"], "b", backend=backend, memory=self.mem, emit=lambda e: None)
        self.assertEqual(report, "done")
        self.assertEqual(backend.calls[1]["container"], "cnt_1")

    def test_hero_refusal(self):
        backend = ScriptedBackend([MockResponse([], "refusal")])
        report, _ = run_hero(ROSTER["scout"], "b", backend=backend, memory=self.mem, emit=lambda e: None)
        self.assertIn("declined", report)

    def test_tool_error_reported_not_raised(self):
        backend = ScriptedBackend([
            MockResponse([{"type": "tool_use", "id": "a", "name": "nope", "input": {}}], "tool_use"),
            MockResponse([{"type": "text", "text": "recovered"}], "end_turn"),
        ])
        report, _ = run_hero(ROSTER["archivist"], "b", backend=backend, memory=self.mem, emit=lambda e: None)
        self.assertEqual(report, "recovered")
        self.assertTrue(backend.calls[1]["messages"][2]["content"][0]["is_error"])

    def test_schemas(self):
        self.assertEqual(ASSIGN_TOOL["input_schema"]["properties"]["hero"]["enum"], list(ROSTER))
        for h in ROSTER.values():
            names = [t["name"] for t in h.tools]
            self.assertEqual(len(names), len(set(names)))


if __name__ == "__main__":
    unittest.main()
