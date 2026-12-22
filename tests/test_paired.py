"""Boundary and regression tests for declarative comparisons."""

import unittest
from copy import deepcopy

from zhixing_habitat.paired import judge, validate_pair

CHECKS = ["images", "sound"]


def observation(index, tokens):
    input_id = f"input-{index}"

    def run(count):
        return {
            "input_id": input_id,
            "checks": dict.fromkeys(CHECKS, True),
            "interventions": 1,
            "tokens": count,
            "elapsed_ms": None,
        }

    return {
        "case": f"test.{index}",
        "input_id": input_id,
        "baseline": run(100),
        "candidate": run(tokens),
    }


class PairTests(unittest.TestCase):
    def setUp(self):
        self.rows = [observation(i, n) for i, n in enumerate([80, 90, 100])]

    def test_exact_threshold_without_secondary_data(self):
        initial = deepcopy(self.rows)
        result = judge(self.rows, CHECKS, "tokens")
        self.assertEqual(result["decision"], "promote")
        self.assertEqual(result["reasons"], [])
        self.assertEqual(result["improvements"], 2)
        self.assertEqual(result["pairs"], 3)
        self.assertEqual(result["totals"]["saved"], 30)
        self.assertEqual(
            result["totals"]["candidate"],
            {
                "tokens": 270,
                "elapsed_ms": None,
                "interventions": 3,
            },
        )
        self.assertEqual([case["saved"] for case in result["cases"]], [20, 10, 0])
        self.assertEqual(self.rows, initial)

    def test_pooled_threshold_uses_exact_integer_arithmetic(self):
        for row in self.rows:
            row["baseline"]["tokens"] *= 10**20
            row["candidate"]["tokens"] *= 10**20
        self.rows[1]["candidate"]["tokens"] += 1
        self.assertEqual(judge(self.rows, CHECKS, "tokens")["decision"], "hold")

    def test_incomplete_evidence(self):
        for size in range(3):
            self.assertEqual(judge(self.rows[:size], CHECKS, "tokens")["decision"], "hold")
        self.rows[0]["candidate"]["tokens"] = 0
        self.rows[1]["candidate"]["tokens"] = 100
        self.assertEqual(judge(self.rows, CHECKS, "tokens")["decision"], "hold")

    def test_primary_metric_switch_and_unknown(self):
        for row in self.rows:
            row["baseline"]["elapsed_ms"] = 10
            row["candidate"]["elapsed_ms"] = 8
        self.rows[0]["candidate"]["tokens"] = None
        self.assertEqual(judge(self.rows, CHECKS, "elapsed_ms")["decision"], "promote")
        result = judge(self.rows, CHECKS, "tokens")
        self.assertEqual(result["decision"], "hold")
        self.assertIsNone(result["totals"]["saved"])
        self.assertIsNone(result["totals"]["candidate"]["tokens"])
        self.assertIsNone(result["cases"][0]["saved"])

    def test_invalid_baseline_blocks_promotion(self):
        self.rows[0]["baseline"]["checks"]["sound"] = False
        result = judge(self.rows, CHECKS, "tokens")
        self.assertEqual(result["decision"], "hold")
        self.assertEqual(result["cases"][0]["baseline_failed"], ["sound"])

    def test_any_regression_vetoes_large_savings_and_small_samples(self):
        self.rows[0]["candidate"]["tokens"] = 0
        for change in [
            {"interventions": 2},
            {"tokens": 101},
            {"checks": {"images": False, "sound": True}},
        ]:
            with self.subTest(change=change):
                rows = deepcopy(self.rows)
                rows[-1]["candidate"].update(change)
                for sample in (rows, rows[-1:]):
                    self.assertEqual(judge(sample, CHECKS, "tokens")["decision"], "reject")

    def test_invalid_configuration(self):
        for checks in [None, [], "images", ["images", "images"], [1], ["bad name"]]:
            with self.subTest(checks=checks), self.assertRaises(ValueError):
                judge([], checks, "tokens")
        with self.assertRaises(ValueError):
            judge(self.rows, CHECKS, "cost")
        with self.assertRaises(ValueError):
            judge({}, CHECKS, "tokens")

    def test_duplicate_case_or_input(self):
        for field in ("case", "input_id"):
            rows = deepcopy(self.rows)
            rows[1][field] = rows[0][field]
            if field == "input_id":
                for side in ("baseline", "candidate"):
                    rows[1][side][field] = rows[0][field]
            with self.assertRaisesRegex(ValueError, f"duplicate {field}"):
                judge(rows, CHECKS, "tokens")

    def test_identity_and_exact_shape(self):
        pair = self.rows[0]
        self.assertEqual(validate_pair(pair, CHECKS), pair)
        for name in ["", "a" * 65, ".test", "a/b", "x\n", 4, "Δ"]:
            with self.assertRaises(ValueError):
                validate_pair(dict(pair, case=name), CHECKS)
        with self.assertRaises(ValueError):
            validate_pair(dict(pair, extra=True), CHECKS)
        for change in [
            {"input_id": "other"},
            {"extra": 1},
            {"checks": {"images": True}},
            {"checks": {"images": 1, "sound": True}},
        ]:
            with self.assertRaises(ValueError):
                validate_pair(dict(pair, baseline={**pair["baseline"], **change}), CHECKS)
        del pair["candidate"]["elapsed_ms"]
        with self.assertRaises(ValueError):
            validate_pair(pair, CHECKS)

    def test_numbers_are_strict(self):
        for field in ("tokens", "elapsed_ms", "interventions"):
            for value in [True, -1, 1.0, "1", float("nan"), float("inf"), None]:
                if value is None and field != "interventions":
                    continue
                pair = observation(1, 0)
                pair["candidate"][field] = value
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    validate_pair(pair, CHECKS)
