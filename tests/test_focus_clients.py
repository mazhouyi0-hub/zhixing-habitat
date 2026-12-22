"""Exercise title selection across fresh CLI processes and the optional stdio client."""

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

from zhixing_habitat.notes import read_note

ROOT = Path(__file__).resolve().parents[1]
TASK = "恢复渲染前应该检查什么？"
OPT_OUT = "不要查历史，" + TASK


class FocusClients(unittest.TestCase):
    def setUp(self):
        self.project = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.handbook = read_note((ROOT / "examples" / "handbook.md").read_bytes())
        self.assertTrue(self.cli("init", "--example")["fixture"])

    def cli(self, *args, project=None, fail=False):
        run = subprocess.run(
            [sys.executable, "-B", "-m", "zhixing_habitat", *args],
            cwd=project or self.project,
            env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
            input="",
            encoding="utf8",
            capture_output=True,
            timeout=15,
        )
        self.assertEqual(run.returncode, 2 if fail else 0, run.stderr)
        if fail:
            self.assertFalse(run.stdout)
            self.assertIn("@topics", json.loads(run.stderr)["error"])
            return
        return json.loads(run.stdout)

    def check_no_bodies(self, result):
        text = str(result)
        for card in self.handbook:
            self.assertNotIn(card["body"], text)

    def check_titles(self, result):
        self.assertEqual(result["mode"], "titles")
        self.assertEqual(result["cards"], [])
        for topic in result["topics"]:
            self.assertLessEqual(topic.keys(), {"ref", "title", "tags"})
            self.assertTrue(topic["ref"].startswith("@read:"))
        self.check_no_bodies(result)
        return result["topics"]

    def choose(self, topics):
        matches = [
            row
            for row in topics
            if any(word in TASK for word in [row["title"], *row.get("tags", [])])
        ]
        self.assertEqual(len(matches), 1)
        return matches[0]

    def check_selection(self, topic, result):
        self.assertEqual(result["mode"], "selected")
        self.assertEqual(len(result["cards"]), 1)
        card = result["cards"][0]
        expected = next(row for row in self.handbook if row["title"] == topic["title"])
        self.assertEqual(card["key"], expected["key"])
        self.assertEqual(card["body"], expected["body"])

    def check_opt_out(self, result):
        self.assertEqual(result["mode"], "no_history")
        self.assertEqual(result["cards"], [])
        self.assertFalse(result.get("topics"))
        self.check_no_bodies(result)

    def test_cli_page_then_read_one_card(self):
        topics = []
        query = "@topics"
        while query:
            page = self.cli("recall", query, "--budget", "300")
            rows = self.check_titles(page)
            self.assertTrue(rows)
            topics.extend(rows)
            self.assertLessEqual(len(topics), len(self.handbook))
            query = page["next"]
            if query:
                self.assertRegex(query, rf"^@topics:{len(topics) + 1}:[a-f0-9]{{20}}$")
        self.assertGreater(len(topics), len(rows))
        self.assertCountEqual(
            [row["title"] for row in topics],
            [card["title"] for card in self.handbook if card["kind"] != "guide"],
        )
        topic = self.choose(topics)
        self.check_selection(topic, self.cli("recall", topic["ref"]))

    def test_cli_rejects_other_project_and_previous_profile(self):
        topic = self.choose(self.cli("recall", "@topics")["topics"])
        other = self.project / "other project"
        other.mkdir()
        self.cli("init", "--example", project=other)
        self.cli("recall", topic["ref"], project=other, fail=True)
        self.cli("profile", "second")
        self.cli("recall", topic["ref"], fail=True)
        refreshed = self.choose(self.cli("recall", "@topics")["topics"])
        self.assertNotEqual(refreshed["ref"], topic["ref"])
        self.check_selection(refreshed, self.cli("recall", refreshed["ref"]))

    def test_cli_opt_out_suppresses_a_matching_query(self):
        self.assertTrue(self.cli("recall", TASK)["cards"])
        self.check_opt_out(self.cli("recall", OPT_OUT))

    @unittest.skipUnless(find_spec("mcp"), "install the mcp extra for the stdio test")
    def test_stdio_shares_cli_references_without_operator_tools(self):
        topic = self.choose(self.cli("recall", "@topics")["topics"])
        asyncio.run(self.exercise_stdio(topic))

    async def exercise_stdio(self, topic):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        params = StdioServerParameters(
            command=sys.executable,
            args=["-B", "-m", "zhixing_habitat", "--project", str(self.project), "serve"],
            env={"PYTHONPATH": str(ROOT / "src")},
        )
        async with (
            asyncio.timeout(45),
            stdio_client(params) as streams,
            ClientSession(*streams) as session,
        ):
            await session.initialize()
            self.assertCountEqual(
                [tool.name for tool in (await session.list_tools()).tools],
                ["habitat_recall", "habitat_advice", "habitat_feedback"],
            )

            async def recall(query):
                result = await session.call_tool("habitat_recall", {"query": query})
                self.assertFalse(result.isError, result.content)
                if query in ("@topics", OPT_OUT):
                    self.check_no_bodies(result.content)
                return result.structuredContent

            brief = await recall("@brief")
            self.assertEqual(brief["mode"], "brief")
            self.assertEqual([card["kind"] for card in brief["cards"]], ["caution"])
            self.assertEqual(self.choose(self.check_titles(await recall("@topics"))), topic)
            self.check_selection(topic, await recall(topic["ref"]))
            self.check_opt_out(await recall(OPT_OUT))
            denied = await session.call_tool("habitat_profile", {"name": "second"})
            self.assertTrue(denied.isError)
            self.check_selection(topic, await recall(topic["ref"]))

            # An operator change must invalidate the reference even in an open session.
            await asyncio.to_thread(self.cli, "profile", "second")
            stale = await session.call_tool("habitat_recall", {"query": topic["ref"]})
            self.assertTrue(stale.isError)
            self.check_no_bodies(stale)
