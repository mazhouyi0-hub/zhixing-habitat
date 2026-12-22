import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class Commands(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def cli(self, *cmd, stdin=None, fail=False, raw=False):
        run = subprocess.run(
            [sys.executable, "-B", "-m", "zhixing_habitat", "--project", str(self.folder), *cmd],
            input=stdin if stdin is not None else "",
            encoding="utf8",
            capture_output=True,
            timeout=15,
        )
        self.assertEqual(run.returncode, 2 if fail else 0, run.stderr)
        if fail:
            self.assertTrue(run.stderr)
            self.assertNotIn("Traceback", run.stderr)
            return run.stderr
        return run.stdout if raw else json.loads(run.stdout)

    def test_demo_export(self):
        name = self.folder / "proof.html"
        r = self.cli("demo", "--html", str(name), "--json")
        self.assertTrue(all(r["checks"].values()))
        self.assertIn("ZhiXing Habitat", name.read_text(encoding="utf8"))
        self.assertNotIn("__HABITAT_REPORT__", name.read_text(encoding="utf8"))
        self.cli("demo", "--html", str(name), fail=True)
        self.assertFalse((self.folder / ".zhixing").exists())
        self.assertIn("name: zhixing-habitat", self.cli("skill", raw=True))

    def test_optional_starter_has_no_external_inputs(self):
        result = self.cli("init", "--auto", "--example")
        self.assertTrue(result["fixture"])
        self.assertEqual((result["live"], result["epoch"]), (10, 2))
        self.assertEqual(self.cli("recall", "恢复渲染")["cards"][0]["key"], "resume")
        self.cli("init", "--example", fail=True)

    def test_embedded_resources_equal_public_copies(self):
        from importlib.resources import files

        root = Path(__file__).resolve().parents[1]
        for name, f in [
            ("handbook.md", "examples/handbook.md"),
            ("SKILL.md", "skills/zhixing-habitat/SKILL.md"),
        ]:
            self.assertEqual(
                files("zhixing_habitat").joinpath("assets/" + name).read_bytes(),
                (root / f).read_bytes(),
            )

    def test_stream(self):
        self.cli("status", fail=True)
        self.cli("init", "--auto")
        self.cli("put", "sync", "--title", "Dashboard", "--body", "Recorded", "--source", "owner")
        self.cli("load", stdin='[{"key":"x","key":"y"}]', fail=True)
        self.cli("load", stdin="null", fail=True)
        epoch = str(self.cli("status")["epoch"])
        args = ["observe", "--epoch", epoch]
        self.cli(*args, "t1", "teach", "harvest tea", "--want", "sync")
        self.cli(*args, "t2", "teach", "harvest rice", "--want", "sync")
        self.cli(*args, "c1", "check", "harvest salad", "--want", "sync")
        self.cli(*args, "c2", "check", "harvest tomatoes", "--want", "sync")
        self.cli(*args, "x", "check", "sailing", "--none")
        self.assertEqual(self.cli("recall", "harvest")["cards"][0]["key"], "sync")
        self.cli("rollback", "1")
        self.assertFalse(self.cli("recall", "harvest")["cards"])
        self.cli("retire", "sync", "--if-rev", "1")
        self.assertEqual(self.cli("cards")["cards"][0]["state"], "retired")
