import tempfile
import unittest
from pathlib import Path

from zhixing_habitat import Habitat, HabitatError


class ScopedTitles(unittest.TestCase):
    def setUp(self):
        case = tempfile.TemporaryDirectory()
        self.addCleanup(case.cleanup)
        self.root = Path(case.name)
        Habitat.init(self.root)
        self.h = self.enterContext(Habitat(self.root))
        self.h.put("one", "Accountability", "Private item 1", source="ref", tags=["test"])
        self.h.put("two", "Verification", "Private item 2", source="ref")
        self.h.put("other", "Guide title", "Not selected", kind="guide", source="ref")

    def test_menu_and_on_demand(self):
        result = self.h.recall("@topics")
        self.assertEqual(len(result["topics"]), 2)
        self.assertNotIn("Private", str(result))
        self.assertNotIn("Guide title", str(result))
        pick = result["topics"][0]
        self.assertEqual(pick["title"], "Accountability")
        self.assertIn("Private item 1", str(self.h.recall(pick["ref"])))
        self.assertNotIn("Private item 2", str(self.h.recall(pick["ref"])))
        self.assertFalse(self.h.recall(pick["ref"], budget=80)["cards"])
        self.assertEqual(self.h.status()["policy"], 0)

    def test_scope_revision_profile(self):
        ref = self.h.recall("@topics")["topics"][0]["ref"]
        b = self.root / "second"
        b.mkdir()
        Habitat.init(b)
        with Habitat(b) as other:
            other.put("one", "Accountability", "Private item 1", source="ref", tags=["test"])
            self.assertRaises(HabitatError, other.recall, ref)
        self.h.profile("another")
        self.assertRaises(HabitatError, self.h.recall, ref)
        ref = self.h.recall("@topics")["topics"][0]["ref"]
        self.h.retire("one", if_rev=1)
        self.assertRaises(HabitatError, self.h.recall, ref)

    def test_affirmative_near_matches(self):
        for prompt in (
            "不要跳过历史 verification",
            "请帮我区别历史 verification 和目前版本",
            "do not skip history verification",
        ):
            self.assertTrue(self.h.recall(prompt)["cards"])

    def test_do_not_use_memory(self):
        self.assertTrue(self.h.recall("别忘了上次的历史 verification")["cards"])
        for s in (
            "请勿读取记忆，verification",
            "只用本条信息，verification",
            "只看这条消息，verification",
            "不要读历史，verification",
            "只用本条信息，不看记忆，Verification",
            "don't use any memory verification",
        ):
            self.assertFalse(self.h.recall(s)["cards"])
            self.assertRaises(
                HabitatError,
                self.h.observe,
                epoch=self.h.status()["epoch"],
                query=s,
                split="teach",
                case="item",
                want=["two"],
            )
        self.assertRaises(HabitatError, self.h.recall, "@read:bad")
        self.assertRaises(HabitatError, self.h.recall, "@topics:0")

    def test_observe_cannot_train_on_reference(self):
        for s in ("@topics", self.h.recall("@topics")["topics"][0]["ref"]):
            self.assertRaises(
                HabitatError,
                self.h.observe,
                epoch=self.h.status()["epoch"],
                query=s,
                split="check",
                case="item",
                want=[],
            )

    def test_watch_binding(self):
        p = self.root / "manual.md"
        p.write_text("v1")
        self.h.put("aaa", "Manual", "First", source="handbook", watch=p.name)
        ref = self.h.recall("@topics")["topics"][0]["ref"]
        p.write_text("v2")
        self.assertRaises(HabitatError, self.h.recall, ref)

    def test_bounded_navigation(self):
        for i in range(10):
            self.h.put(f"extra{i}", "A title", "Body", source="owner")
        menu = self.h.recall("@topics")
        self.assertTrue(menu["next"])
        second = self.h.recall(menu["next"])
        self.assertFalse(second["next"])
        self.assertEqual(len(menu["topics"] + second["topics"]), 12)
