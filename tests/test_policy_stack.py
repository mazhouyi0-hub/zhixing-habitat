import tempfile
import unittest

from zhixing_habitat import Habitat


class StackTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        Habitat.init(d.name, auto=True)
        self.h = self.enterContext(Habitat(d.name))
        self.epoch = self.h.load(
            [dict(key=k, title="Generic", body="A short guide", source="local") for k in "abcz"]
        )["epoch"]

    def record(self, token, i, want, split="check"):
        return self.h.observe(
            case=token + str(i),
            query=f"{token} detail{token}{i}",
            want=list(want),
            split=split,
            epoch=self.epoch,
        )

    def train(self, token, want):
        for i in (0, 1):
            self.record(token, i, want, "teach")

    def confirm(self, token, want):
        for i in (2, 3):
            self.record(token, i, want)
        return self.record("neutral" + token, 0, "")["policy"]

    def both(self):
        self.train("alpha", "z")
        a = self.confirm("alpha", "z")
        self.train("beta", "abc")
        b = self.confirm("beta", "abc")
        self.assertEqual((a, b), (1, 2))

    def test_nearest_safe_policy_survives(self):
        self.both()
        r = self.record("beta", 5, "")
        self.assertEqual(r["policies"], [2])
        self.assertEqual(r["policy"], 1)
        self.assertEqual([r["key"] for r in self.h.recall("alpha")["cards"]], ["z"])
        self.assertFalse(self.h.recall("beta")["cards"])

    def test_known_false_hit_in_older_parent_requires_extra_unwind(self):
        self.both()
        self.h.observe(
            case="combined",
            query="alpha beta",
            want=["a", "b", "c"],
            split="check",
            epoch=self.epoch,
        )
        self.assertEqual(self.h.rollback(2)["reverted"], [2, 1])
        self.assertFalse(self.h.recall("alpha beta")["cards"])
        self.assertEqual(self.h.history()[1]["operation"], "unsafe_parent")

    def test_independent_terms_and_rebased_evidence(self):
        self.train("alpha", "z")
        self.train("beta", "abc")
        self.assertEqual(len(self.h.status()["pending_policies"]), 2)
        self.record("alpha", 2, "z")
        self.assertEqual(self.confirm("beta", "abc"), 2)
        self.assertEqual([card["key"] for card in self.h.recall("beta")["cards"]], ["a", "b", "c"])
        self.assertFalse(self.h.recall("alpha")["cards"])
        self.assertEqual(self.h.status()["pending_policies"], [{"id": 3, "state": "frozen"}])
        self.record("alpha", 3, "z")
        self.assertEqual(self.h.policies()["policies"][-1]["evidence"]["fresh"], 1)
        self.assertEqual(self.record("alpha", 4, "z")["decision"], "frozen")
        self.assertEqual(self.record("neutralalpha", 1, "")["decision"], "active")

    def test_sibling_is_refrozen_after_counterexample_and_keeps_learning(self):
        self.train("alpha", "z")
        self.train("beta", "a")
        self.assertEqual(self.confirm("beta", "a"), 2)
        self.record("alpha", 5, "z")
        self.assertEqual(self.record("beta", 7, "")["decision"], "reverted")
        self.assertEqual(self.h.status()["pending_policies"], [{"id": 4, "state": "frozen"}])
        self.assertEqual(self.record("alpha", 6, "z")["evidence"]["fresh"], 1)
        self.assertEqual(self.record("other", 1, "")["decision"], "frozen")
        self.assertEqual(self.record("alpha", 7, "z")["decision"], "active")
        self.assertEqual(self.h.recall("alpha")["cards"][0]["key"], "z")
        self.assertEqual(self.h.recall("beta")["cards"], [])

    def test_manual_rollback_keeps_pending_sibling(self):
        self.train("alpha", "z")
        self.train("beta", "a")
        self.h.rollback(self.confirm("beta", "a"))
        self.assertEqual(self.confirm("alpha", "z"), 4)
        self.assertEqual(self.h.recall("beta")["cards"], [])
