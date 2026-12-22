import tempfile
import unittest
from pathlib import Path

from zhixing_habitat import Habitat, HabitatError
from zhixing_habitat.demo import example_pair, run


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.project = Path(d.name)
        Habitat.init(self.project, auto=True)
        self.h = self.enterContext(Habitat(self.project))
        self.epoch = self.h.load(
            [
                dict(key=k, kind="guide", title="Lights " + k, body="Observe sound", source="lab")
                for k in ("first", "second")
            ]
        )["epoch"]
        self.track(self.h)

    @staticmethod
    def track(h):
        return h.track("listen", baseline="first", candidate="second", checks=["picture", "audio"])

    def record(self, case, *args, **kw):
        return self.h.pair("listen", example_pair(case, *args, **kw), epoch=self.epoch)

    def promote(self):
        return [self.record(key, 540)["state"] for key in ("p1", "p2", "p3")]

    def test_guides_only_via_gate(self):
        self.assertFalse(self.h.recall("lights")["cards"])
        self.assertRaises(
            HabitatError,
            self.h.observe,
            case="x",
            split="teach",
            query="shortcut",
            want=["second"],
            epoch=self.epoch,
        )
        self.assertEqual(self.h.advice("listen")["guide"]["key"], "first")
        self.assertEqual(self.promote(), ["collect", "collect", "active"])
        with Habitat(self.project) as a:
            self.assertEqual(a.advice("listen")["guide"]["key"], "second")
        self.assertEqual(self.record("p4", 5, sound=False)["state"], "reverted")
        self.assertRaises(HabitatError, self.record, "p5", 500)
        self.assertEqual(self.h.advice("listen")["guide"]["key"], "first")

    def test_autonomy_loss_cannot_win(self):
        self.assertEqual(self.record("p1", 1, interventions=1)["state"], "rejected")
        self.assertRaises(HabitatError, self.track, self.h)

    def test_uncertain_baseline_withdraws(self):
        self.promote()
        result = self.record("incomplete", None)
        self.assertEqual(result["state"], "reverted")
        self.assertIsNone(result["evaluation"]["totals"]["saved"])

    def test_duplicate_and_conflicting_pair(self):
        self.record("p", 500)
        self.assertTrue(self.record("p", 500)["duplicate"])
        self.assertRaises(HabitatError, self.record, "p", 300)
        other = example_pair("p", 500)
        other["case"] = "alias"
        self.assertRaises(HabitatError, self.h.pair, "listen", other, epoch=self.epoch)
        self.assertEqual(self.h.comparison("listen")["evaluation"]["pairs"], 1)

    def test_revoke_manually(self):
        self.assertRaises(
            HabitatError, self.h.set_track, "listen", epoch=self.epoch, action="approve"
        )
        self.promote()
        self.h.set_track("listen", epoch=self.epoch, action="rollback")
        self.assertEqual(self.h.advice("listen")["choice"], "baseline")

    def test_manual_mode_cannot_ignore_regression(self):
        p = self.project / "alternate"
        p.mkdir()
        Habitat.init(p)
        self.h = self.enterContext(Habitat(p))
        for k in ("first", "second"):
            self.epoch = self.h.put(k, "A", "B", source="s", kind="guide")["epoch"]
        self.track(self.h)
        self.assertEqual(self.promote()[-1], "ready")
        self.h.set_track("listen", epoch=self.epoch, action="approve")
        self.assertEqual(self.record("extra", 30, interventions=1)["state"], "reverted")
        self.assertEqual(self.h.advice("listen")["choice"], "baseline")

    def test_model_upgrade_cannot_inherit_unchecked_approval(self):
        self.promote()
        self.h.profile("next")
        self.assertRaises(HabitatError, self.h.advice, "listen")
        self.assertEqual(self.h.comparison("listen", epoch=self.epoch)["state"], "active")
        self.track(self.h)
        self.assertRaises(HabitatError, self.record, "p7", 200)
        self.assertEqual(self.h.advice("listen")["choice"], "baseline")

    def test_invalidated_source_cannot_offer_candidate(self):
        p = self.project / "handbook.md"
        p.write_text("v1")
        self.epoch = self.h.put(
            "second", "New", "live", kind="guide", source="edit", watch=p.name, if_rev=1
        )["epoch"]
        self.track(self.h)
        self.promote()
        p.write_text("v2")
        self.assertRaises(HabitatError, self.h.advice, "listen")
        self.assertEqual(self.h.status()["tracks"], {})

    def test_deterministic_demo(self):
        a = run()
        self.assertEqual(a, run())
        self.assertTrue(a["fixture"])
        self.assertTrue(all(a["checks"].values()))
        self.assertEqual(a["workflow"]["last_decision"], "reverted")
