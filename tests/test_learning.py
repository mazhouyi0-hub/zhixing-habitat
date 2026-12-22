import tempfile
import unittest
from pathlib import Path

from zhixing_habitat import Habitat, HabitatError


class LearnTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.project = Path(d.name)
        Habitat.init(self.project, auto=True)
        self.h = self.enterContext(Habitat(self.project))
        self.epoch = self.h.put("sync", "Synchronization", "Use the current build.", source="spec")[
            "epoch"
        ]

    def sample(self, name, query, want=None, split="check"):
        return self.h.observe(
            case=name,
            split=split,
            query=query,
            want=["sync"] if want is None else want,
            epoch=self.epoch,
        )

    def fit(self):
        self.sample("t1", "lantern morning", split="teach")
        return self.sample("t2", "lantern evening", split="teach")

    def probes(self):
        self.sample("c1", "lantern reset")
        self.sample("c2", "lantern repair")
        return self.sample("control", "stellar weather", [])

    def test_auto_fresh_user_and_rollback(self):
        self.assertFalse(self.h.recall("lantern")["cards"])
        self.assertEqual(self.fit()["decision"], "frozen")
        self.assertFalse(self.h.recall("lantern")["cards"])
        self.assertEqual(self.probes()["decision"], "active")
        with Habitat(self.project) as another_agent:
            self.assertEqual(another_agent.recall("lantern")["cards"][0]["key"], "sync")
            self.assertEqual(another_agent.recall("lantern", limit=1)["policy"], 0)
            self.assertNotIn("lantern", " ".join(another_agent.db.iterdump()))
        incident = self.sample("exception", "lantern festival", [])
        self.assertEqual(incident["decision"], "reverted")
        self.assertEqual(self.h.status()["policy"], 0)
        self.assertEqual(self.h.evolve()["decision"], "collect")
        self.assertFalse(self.h.recall("lantern")["cards"])
        self.assertEqual(self.h.policies()["policies"][0]["state"], "reverted")

    def test_old_probes_cannot_certify_future_change(self):
        self.probes()
        self.fit()
        outcome = self.h.evolve()
        self.assertEqual(outcome["evidence"]["fresh"], 0)
        self.assertEqual(outcome["decision"], "frozen")

    def test_inadequate_evidence_never_promotes(self):
        self.fit()
        self.sample("u1", "lantern delta")
        self.sample("u2", "lantern beta")
        result = self.h.evolve()
        self.assertEqual(result["decision"], "frozen")
        self.assertRaises(HabitatError, self.h.evolve, approve=result["candidate"])

    def test_no_duplicate_credit(self):
        self.fit()
        self.sample("x", "lantern reset")
        self.assertEqual(self.sample("x", "lantern reset")["decision"], "duplicate")
        for args in [("y", "RESET, Lantern"), ("x", "other"), ("another", "morning lantern")]:
            self.assertRaises(HabitatError, self.sample, *args)
        self.assertEqual(self.h.status()["samples"]["check"], 1)

    def test_bad_samples(self):
        for kwargs in (
            dict(want=["ghost"]),
            dict(query="..."),
            dict(split="train"),
            dict(want=["sync", "sync"]),
            dict(want="sync"),
            dict(case="x y"),
        ):
            base = dict(query="northern", case="t", split="check", want=["sync"], epoch=self.epoch)
            self.assertRaises(HabitatError, self.h.observe, **(base | kwargs))

    def test_manual_requires_qualified_version(self):
        other = self.project / "manual"
        other.mkdir()
        Habitat.init(other)
        self.h = self.enterContext(Habitat(other))
        self.epoch = self.h.put("sync", "Preparation", "Task", source="fixture")["epoch"]
        self.fit()
        r = self.probes()
        self.assertEqual(r["decision"], "ready")
        self.assertFalse(self.h.recall("lantern")["cards"])
        self.assertRaises(HabitatError, self.h.evolve, approve=500)
        self.assertEqual(self.h.evolve(approve=r["candidate"])["decision"], "active")
        self.assertRaises(HabitatError, self.h.rollback, policy=55)
        self.h.rollback(r["candidate"])
        self.assertFalse(self.h.recall("lantern")["cards"])

    def test_fresh_failure_vetoes(self):
        self.fit()
        result = self.sample("trap", "lantern fish", [])
        self.assertEqual(result["decision"], "rejected")
        self.assertIn("trap", result["evidence"]["regressions"])
        self.assertEqual(self.h.status()["policy"], 0)
        self.assertEqual(self.h.evolve()["decision"], "collect")

    def test_previous_regression_retained_before_freeze(self):
        self.sample("earlier", "lantern drawings", [])
        self.assertEqual(self.fit()["decision"], "rejected")

    def test_conflicting_training_cannot_learn(self):
        self.sample("a", "lantern one", split="teach")
        self.sample("b", "lantern two", [], split="teach")
        self.assertEqual(self.sample("c", "lantern three", split="teach")["decision"], "collect")

    def test_chinese_works_with_previously_unknown_local_names(self):
        for i, query in enumerate(["晨星进度", "晨星恢复", "晨星对齐", "晨星发布"]):
            self.sample(f"zh{i}", query, split="teach" if i < 2 else "check")
        self.sample("negative", "书店", [])
        self.assertEqual(self.h.recall("晨星")["cards"][0]["key"], "sync")

    def test_learn_to_abstain(self):
        self.epoch = self.h.put("fruit", "Apple", "Produce reference", source="catalog")["epoch"]
        for i, query in enumerate(
            [
                "Apple device desktop",
                "Apple device headset",
                "Apple device software",
                "Apple device display",
            ]
        ):
            self.sample(f"off{i}", query, [], split="teach" if i < 2 else "check")
        self.sample("offguard", "sailboat", [])
        self.assertFalse(self.h.recall("Apple device Watch")["cards"])
        self.assertEqual(self.h.recall("Apple")["cards"][0]["key"], "fruit")

    def test_may_not_silence_card_on_its_own_name(self):
        self.sample("a", "synchronization problem", [], split="teach")
        self.sample("b", "synchronization ticket", [], split="teach")
        self.assertIsNone(self.h.status()["candidate"])

    def test_caution_cannot_be_suppressed(self):
        self.epoch = self.h.put(
            "warn", "Launch", "Check ownership", kind="caution", source="manual"
        )["epoch"]
        self.sample("a", "launch today", [], split="teach")
        r = self.sample("b", "launch now", [], split="teach")
        self.assertEqual(r["decision"], "collect")
        self.assertEqual(self.h.recall("launch")["cards"][0]["kind"], "caution")

    def test_profile_and_rev_change_restart_evidence(self):
        self.fit()
        self.probes()
        self.assertEqual(self.h.profile("v2")["epoch"], self.epoch + 1)
        self.assertRaises(HabitatError, self.sample, "stale", "wrong")
        self.h.profile("default")
        self.assertEqual(self.h.status()["policy"], 0)
        self.assertFalse(self.h.recall("lantern")["cards"])
        self.epoch = self.h.status()["epoch"]
        self.fit()
        self.probes()
        self.h.put("sync", "Updated", "New procedure", if_rev=1, source="r2")
        self.assertEqual(self.h.status()["policy"], 0)

    def test_stack_can_unwind_without_losing_older_policy(self):
        self.fit()
        parent = self.probes()["policy"]
        self.sample("l1", "yellow bow", split="teach")
        self.sample("l2", "yellow note", split="teach")
        self.sample("l3", "yellow map")
        self.sample("l4", "yellow case")
        new = self.sample("l5", "fresh music", [])["policy"]
        self.assertNotEqual(new, parent)
        self.assertRaises(HabitatError, self.h.rollback, parent)
        self.h.rollback(new)
        self.assertEqual(self.h.status()["policy"], parent)
        self.assertEqual(self.h.recall("lantern")["cards"][0]["key"], "sync")
