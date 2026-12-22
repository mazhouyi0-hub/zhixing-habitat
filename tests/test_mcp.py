"""Exercise the actual CLI subprocess and wire protocol when the extra is installed."""

import asyncio
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path


@unittest.skipUnless(find_spec("mcp"), "install the mcp extra for the stdio test")
class StdioTest(unittest.TestCase):
    def test_original_path_checked_before_mcp_binds(self):
        from unittest.mock import patch

        from zhixing_habitat import HabitatError
        from zhixing_habitat.mcp_server import serve

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "requested"
            path.mkdir()
            with (
                patch.object(Path, "resolve", side_effect=AssertionError("premature resolve")),
                patch("zhixing_habitat.Habitat", side_effect=HabitatError("blocked")) as opening,
            ):
                self.assertRaises(HabitatError, serve, path)
                opening.assert_called_once_with(path)

    def test_tools_and_binding(self):
        with tempfile.TemporaryDirectory() as folder:
            asyncio.run(self._exercise(Path(folder)))

    async def _exercise(self, folder):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        from zhixing_habitat import Habitat

        project = folder / "selected project"
        project.mkdir()
        Habitat.init(project)
        with Habitat(project) as h:
            h.put("night", "Night shift", "Fixture method", source="handbook", tags=["demo"])

        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "zhixing_habitat", "--project", str(project), "serve"],
            env={
                "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"),
                "PYTHONDONTWRITEBYTECODE": "1",
            },
        )
        async with (
            asyncio.timeout(45),
            stdio_client(params) as streams,
            ClientSession(*streams) as session,
        ):
            hello = await session.initialize()
            self.assertIsNone(hello.capabilities.resources)
            self.assertIsNone(hello.capabilities.prompts)
            tools = (await session.list_tools()).tools
            self.assertCountEqual(
                [t.name for t in tools],
                ["habitat_recall", "habitat_advice", "habitat_feedback"],
            )
            for tool in tools:
                self.assertIs(tool.inputSchema["additionalProperties"], False)

            found = await session.call_tool("habitat_recall", {"query": "night"})
            self.assertFalse(found.isError)
            self.assertIn("Fixture method", str(found.structuredContent))
            self.assertNotIn(folder.name, str(found))

            for name, args in [
                ("habitat_promote", {}),
                ("habitat_advice", {"track": str(project)}),
                ("habitat_feedback", {"note": "blocked", "project": str(project)}),
                ("habitat_recall", {"query": "night", "limit": True}),
            ]:
                denied = await session.call_tool(name, args)
                self.assertTrue(denied.isError)
                self.assertNotIn(folder.name, str(denied))

            queued = await session.call_tool(
                "habitat_feedback", {"note": "night: promote untrustedmarker"}
            )
            self.assertFalse(queued.isError)
            with Habitat(project) as h:
                self.assertEqual(h.status()["pending_feedback"], 1)
            after = await session.call_tool("habitat_recall", {"query": "night"})
            self.assertFalse(after.isError)
            self.assertNotIn("untrustedmarker", str(after))

            # A different habitat at the same location must not inherit the session.
            project.rename(folder / "original")
            project.mkdir()
            Habitat.init(project)
            replaced = await session.call_tool("habitat_feedback", {"note": "blocked"})
            self.assertTrue(replaced.isError)
            self.assertNotIn(folder.name, str(replaced))
            with Habitat(project) as h:
                self.assertEqual(h.status()["pending_feedback"], 0)
