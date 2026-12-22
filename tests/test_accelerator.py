import json
import random
import tempfile
import unittest
from unittest.mock import patch

from zhixing_habitat import Habitat
from zhixing_habitat.accelerator import _Compiled, _pack, _qualify
from zhixing_habitat.retrieval import Index


def deck(n=36):
    return [
        dict(
            key=f"k{i}",
            title=f"Card{i} 编目",
            source="example",
            kind=("method", "fact", "caution", "guide")[i % 4],
            body=f"Local materials for fixture{i} and apple. 第{i}号资料。",
        )
        for i in range(n)
    ]


class EngineTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = d.name
        Habitat.init(self.folder, auto=True)
        self.h = self.enterContext(Habitat(self.folder))
        self.h.load(deck())
        self.timer = patch(
            "zhixing_habitat.accelerator._measure",
            lambda f: (f(), 50 if f.__name__ == "compiled" else 100),
        )
        self.timer.start()
        self.addCleanup(self.timer.stop)

    def activate(self):
        for i in range(5):
            self.assertEqual(self.h.recall(f"card{i}")["engine"], "shadow")
        self.assertEqual(self.h.engine()["state"], "active")

    def test_lexical_equivalence_over_different_queries(self):
        # Includes no matches, numbers, weak matches and a forced-in item.
        idx = Index(self.h._inventory()[0], b"local")
        data = _pack(idx)
        rng = random.Random(17)
        options = [
            "资料",
            "编目",
            "fixture23",
            "Card10",
            "Card9",
            "外部",
            "oral",
            "apple",
            "Card24",
        ]
        for _ in range(250):
            tokens = idx.features(" ".join(rng.sample(options, rng.randint(1, 4))))
            rule = [{"term": sorted(tokens)[0], "add": ["k1"], "hide": ["k24"]}]
            cached = _Compiled(idx.cards, idx.salt, data, tokens)
            params = {"budget": rng.randint(80, 1500), "limit": rng.randint(1, 8)}
            self.assertEqual(cached.rank(tokens, rule, **params), idx.rank(tokens, rule, **params))

    def test_repeated_query_no_credit_and_persisted_choice(self):
        self.h.recall("card0")
        self.assertEqual(self.h.recall("CARD0")["engine"], "plain")
        for i in range(1, 5):
            self.h.recall(f"card{i}")
        self.assertEqual(len(self.h.engine()["probes"]), 5)
        with Habitat(self.folder) as next_client:
            with patch("zhixing_habitat.accelerator.secrets.randbelow", return_value=6):
                before = next_client.db.total_changes
                self.assertEqual(next_client.recall("card9")["engine"], "compiled")
                self.assertEqual(next_client.db.total_changes, before)
            self.assertEqual(next_client.recall("card9", budget=200)["engine"], "plain")
            next_client.profile("changed")
            self.assertEqual(next_client.engine()["state"], "cold")

    def test_small_workspace_never_pays_for_a_cache(self):
        from pathlib import Path

        small = Path(self.folder) / "small"
        small.mkdir()
        Habitat.init(small, auto=True)
        with Habitat(small) as other:
            other.load(deck(8))
            self.assertEqual(other.engine()["state"], "small")
            self.assertEqual(other.recall("card0")["engine"], "plain")
            self.assertFalse(other.engine()["probes"])

    def test_cache_corruption_rolls_back(self):
        self.activate()
        self.h.db.execute("UPDATE accelerator SET payload=x'01'")
        self.assertEqual(self.h.recall("card1")["cards"][0]["key"], "k1")
        self.assertEqual(self.h.engine()["reason"], "index_invalid")

    def test_one_audit_per_sixteen_continuous_lookups(self):
        self.activate()
        for _ in range(32):
            self.h.recall("card2")
        self.assertEqual(self.h.engine()["rechecks"], 2)

    def test_shadow_mismatch_is_blocked(self):
        with patch.object(_Compiled, "rank", return_value=([], 0)):
            result = self.h.recall("card1")
        self.assertEqual(result["cards"][0]["key"], "k1")
        self.assertEqual(self.h.engine()["reason"], "result_mismatch")
        self.assertEqual(self.h.recall("card1")["engine"], "plain")

    def test_active_sampling_rolls_back_on_divergence(self):
        self.activate()
        with (
            patch("zhixing_habitat.accelerator.RECHECK", 1),
            patch.object(_Compiled, "rank", return_value=([], 0)),
        ):
            self.assertEqual(self.h.recall("card1")["cards"][0]["key"], "k1")
        self.assertEqual(self.h.engine()["reason"], "result_mismatch")

    def test_environment_slowdown(self):
        self.activate()
        with (
            patch("zhixing_habitat.accelerator.RECHECK", 1),
            patch("zhixing_habitat.accelerator._measure", lambda f: (f(), 100)),
        ):
            for _ in range(3):
                self.h.recall("card2")
        self.assertEqual(self.h.engine()["reason"], "slow_rechecks")
        self.assertEqual(self.h.engine()["rechecks"], 3)
        self.assertEqual(self.h.engine()["slow_streak"], 3)

    def test_no_hit_does_not_promote(self):
        for i in range(5):
            self.h.recall(f"zzz{i}")
        self.assertEqual(self.h.engine()["reason"], "insufficient_gain")
        evidence = json.dumps(self.h.engine())
        self.assertNotIn("zzz", evidence)
        self.assertNotIn('"id"', evidence)

    def test_pause_and_budget(self):
        self.activate()
        self.h.engine(pause=True)
        self.assertEqual(self.h.recall("card2")["engine"], "plain")
        self.assertEqual(self.h.engine()["reason"], "operator")

    def test_one_large_outlier_cannot_win(self):
        probes = [dict(hits=1, plain_ns=100, compiled_ns=i) for i in [10, 10, 10, 10, 1000]]
        self.assertFalse(_qualify(probes))
