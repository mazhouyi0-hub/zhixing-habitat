"""Cautions precede title selection. Test real UTC boundaries and exclusions."""

import tempfile
import unittest
from unittest.mock import patch

from zhixing_habitat import Habitat, HabitatError


class BriefTest(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        Habitat.init(tmp)
        self.h = self.enterContext(Habitat(tmp))
        self.h.put("old", "Fact", "Unrelated background", source="note")
        self.h.put("safe", "Limit", "Keep review", source="manual", kind="caution")
        self.h.put("unapproved", "Try", "Skip review", source="fixture", kind="guide")

    def test_cautions_only(self):
        result = self.h.recall("@brief")
        self.assertEqual(result["mode"], "brief")
        self.assertEqual([r["key"] for r in result["cards"]], ["safe"])
        self.assertNotIn("Unrelated background", str(result))
        self.assertNotIn("Skip review", str(result))
        self.assertIsNone(result["next"])
        self.assertEqual(result["policy"], 0)
        self.assertTrue(result["advisory_only"])

    def test_page_without_dropping_a_caution(self):
        for n in range(11):
            self.h.put(f"c{n}", "Warning", "Check first", kind="caution", source="doc")
        cursor = "@brief"
        seen = []
        while cursor:
            result = self.h.recall(cursor, budget=310)
            self.assertLessEqual(result["characters"], 310)
            self.assertTrue(result["cards"])
            seen.extend(v["key"] for v in result["cards"])
            self.assertEqual(result["omitted"], 12 - len(seen))
            cursor = result["next"]
        self.assertEqual(len(set(seen)), 12)
        self.assertRaises(HabitatError, self.h.recall, "@brief", budget=80)

    def test_expiration_removes_title_reference_and_caution(self):
        with patch("zhixing_habitat.catalog._today", return_value="2030-09-01"):
            self.h.put(
                "fast",
                "Short life",
                "Gone later",
                source="trial",
                expires="2030-09-02",
                kind="caution",
            )
            ref = next(
                i["ref"] for i in self.h.recall("@topics")["topics"] if i["title"] == "Short life"
            )
            self.assertIn("Gone later", str(self.h.recall(ref)))
        with patch("zhixing_habitat.catalog._today", return_value="2030-09-02"):
            self.assertRaises(HabitatError, self.h.recall, ref)
            for query in ("@brief", "@topics", "short life"):
                self.assertNotIn("Short life", str(self.h.recall(query)))

    def test_reference_cannot_skip_a_caution_when_first_page_shrinks(self):
        for n in range(10):
            self.h.put(f"c{n}", "Limit", "Check", source="owner", kind="caution")
        cursors = [self.h.recall(q, budget=4000)["next"] for q in ("@brief", "@topics")]
        self.assertTrue(all(cursors))
        for cursor in cursors:
            self.assertTrue(self.h.recall(cursor))
            self.assertRaises(
                HabitatError, self.h.recall, cursor[:-1] + ("1" if cursor[-1] == "0" else "0")
            )
        self.h.retire("c0", if_rev=1)
        for cursor in cursors:
            self.assertRaises(HabitatError, self.h.recall, cursor)
        self.assertIn("c8", [c["key"] for c in self.h.recall("@brief", budget=4000)["cards"]])

    def test_cursors_are_scoped_by_workspace_and_command(self):
        for n in range(10):
            self.h.put(f"c{n}", "Limit", "Check", source="owner", kind="caution")
        cursor = self.h.recall("@brief", budget=4000)["next"]
        self.assertRaises(HabitatError, self.h.recall, cursor.replace("@brief", "@topics"))
        with tempfile.TemporaryDirectory() as d:
            Habitat.init(d)
            with Habitat(d) as peer:
                for n in range(13):
                    peer.put(f"c{n}", "Limit", "Check", source="owner", kind="caution")
                self.assertEqual(peer.status()["epoch"], self.h.status()["epoch"])
                self.assertRaises(HabitatError, peer.recall, cursor)

    def test_control_strings_cannot_become_labels(self):
        epoch = self.h.status()["epoch"]
        for query in ("@brief", "@brief:2", "@topics", "@read:madeup"):
            self.assertRaises(
                HabitatError,
                self.h.observe,
                case="foo",
                split="teach",
                query=query,
                want=["safe"],
                epoch=epoch,
            )
        for query in ("@brief:0", "@brief:456", "@read:bad", "@topics:"):
            self.assertRaises(HabitatError, self.h.recall, query)
        self.assertEqual(self.h.status()["samples"]["teach"], 0)
