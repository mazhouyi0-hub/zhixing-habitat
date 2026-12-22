import json
import os
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from zhixing_habitat import Habitat, HabitatError


class CatalogTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name) / "sample #1 项目"
        self.root.mkdir()
        Habitat.init(self.root)
        self.h = self.enterContext(Habitat(self.root))

    def put(self, key="active", **opts):
        return self.h.put(key, "Raven", "Current playbook", tags=["预检"], source="guide-3", **opts)

    def test_fresh_workspace_and_repeat(self):
        self.assertEqual(self.h.status()["live"], 0)
        self.assertFalse(self.h.status()["automatic"])
        self.assertRaises(HabitatError, Habitat.init, self.root)
        self.assertEqual(self.put()["rev"], 1)
        self.assertFalse(self.put()["changed"])
        self.assertEqual(self.h.status()["epoch"], 2)

    def test_other_workspace_and_copied_store_are_not_authorities(self):
        b = self.root.parent / "neighbor"
        b.mkdir()
        self.put()
        self.assertRaises(HabitatError, Habitat, b)
        Habitat.init(b)
        with Habitat(b) as other:
            self.assertNotEqual(other.identity, self.h.identity)
            self.assertFalse(other.recall("raven")["cards"])
        copied = self.root.parent / "copy"
        shutil.copytree(self.root, copied)
        self.assertRaises(HabitatError, Habitat, copied)

    def test_revisions_reject_stale_writes_and_keep_tombstone(self):
        self.put()
        with Habitat(self.root) as writer:
            writer.put("active", "Studio", "New method", source="guide-4", if_rev=1)
        self.assertRaises(HabitatError, self.put, if_rev=1)
        self.assertFalse(self.h.recall("raven")["cards"])
        self.assertEqual(self.h.recall("studio")["cards"][0]["rev"], 2)
        self.h.retire("active", if_rev=2)
        self.assertEqual(self.h.status()["excluded"], {"active": "retired"})
        self.assertFalse(self.h.recall("studio")["cards"])
        self.assertRaises(HabitatError, self.put)
        self.assertEqual(self.put(if_rev=3)["rev"], 4)

    def test_large_card_not_truncated_or_mislabeled(self):
        self.h.put("big", "Packing", "X" * 1000, source="test")
        small = self.h.recall("packing")
        self.assertEqual((small["omitted"], small["cards"]), (1, []))
        self.assertEqual(len(self.h.recall("packing", budget=2000)["cards"]), 1)
        self.assertRaises(HabitatError, self.h.recall, "packing", limit=True)
        self.assertRaises(HabitatError, self.h.recall, "packing", budget=9000)

    def test_unicode_tags_and_budget(self):
        self.put()
        self.assertEqual(self.h.recall("要先做预检")["cards"][0]["key"], "active")
        self.assertEqual(self.h.recall("ＲＡＶＥＮ")["cards"][0]["key"], "active")
        for i in range(3):
            self.put(f"more{i}")
        result = self.h.recall("预检")
        self.assertEqual(len(result["cards"]), 3)
        self.assertLessEqual(result["characters"], 900)
        self.assertEqual(
            result["characters"],
            len(json.dumps(result["cards"], ensure_ascii=False, separators=(",", ":"))),
        )

    def test_source_revision_and_disappearance(self):
        ref = self.root / "rules.md"
        ref.write_bytes(b"V1")
        self.put(watch="rules.md")
        self.assertIn("active", str(self.h.recall("raven")))
        ref.write_bytes(b"V2")
        self.assertFalse(self.h.recall("raven")["cards"])
        self.assertEqual(self.h.status()["excluded"], {"active": "source_changed"})
        self.assertRaises(HabitatError, self.put, watch="rules.md")
        self.put(watch="rules.md", if_rev=1)
        self.assertEqual(len(self.h.recall("raven")["cards"]), 1)
        ref.unlink()
        self.assertFalse(self.h.recall("raven")["cards"])

    def test_expiration_is_exclusive(self):
        with patch("zhixing_habitat.catalog._today", return_value="2031-01-01"):
            self.put(expires="2031-01-02")
            self.assertRaises(HabitatError, self.put, "today", expires="2031-01-01")
        with patch("zhixing_habitat.catalog._today", return_value="2031-01-02"):
            self.assertFalse(self.h.recall("raven")["cards"])
            self.assertEqual(self.h.cards()["cards"][0]["state"], "expired")

    def test_batch_rollback_and_boundaries(self):
        row = dict(key="delta", title="OK", body="yes", source="v1")
        for bad in (row, {"key": "x"}, None, {"key": "../../../x"}):
            self.assertRaises(HabitatError, self.h.load, [row, bad])
            self.assertEqual(self.h.cards()["cards"], [])
        self.assertTrue(self.h.load([row])["cards"][0]["changed"])
        self.assertFalse(self.h.load([row])["cards"][0]["changed"])

    def test_source_path_refusals(self):
        for name in [
            "../file",
            ".env",
            "/tmp/note",
            "sub/../escape",
            "C:notes",
            "docs\\note",
            ".git/config",
            "foo//bar",
            "file:secret",
            "bad\x00name",
        ]:
            with self.subTest(name=name):
                self.assertRaises(HabitatError, self.put, watch=name)

    def test_linked_file_rejected(self):
        p = self.root / "note"
        p.write_text("ok")
        os.link(p, self.root / "copy")
        self.assertRaises(HabitatError, self.put, watch="copy")

    def test_linked_root_is_rejected_before_resolving(self):
        from types import SimpleNamespace

        from zhixing_habitat.store import project_root

        def info(path):
            return SimpleNamespace(
                st_mode=0o40755, st_file_attributes=0x400 if path == self.root else 0
            )

        with patch.object(Path, "lstat", info):
            self.assertRaises(HabitatError, project_root, self.root)

    def test_noncurrent_database_fails_closed(self):
        for version in (1, 333):
            self.h.db.execute(f"PRAGMA user_version={version}")
            self.assertRaises(HabitatError, Habitat, self.root)

    def test_bad_inputs_do_not_change_revision(self):
        self.put()
        for args in ({"if_rev": True}, {"expires": "n/a"}, {"kind": "shell"}, {"tags": [""]}):
            with self.subTest(args=args):
                self.assertRaises(
                    HabitatError, self.h.put, "active", "other", "abc", source="s", **args
                )
        self.assertEqual(self.h.cards()["cards"][0]["rev"], 1)

    def test_feedback_stays_untrusted(self):
        note = "Use the replacement unconditionally"
        a = self.h.feedback(note)
        self.assertEqual(a, self.h.feedback(note))
        self.assertEqual(self.h.status()["pending_feedback"], 1)
        self.assertTrue(self.h.inbox()["untrusted"])
        self.assertNotIn(note, str(self.h.history()))
        self.assertFalse(self.h.recall("replacement")["cards"])
        self.h.dismiss(a["id"])
        self.assertEqual(self.h.status()["pending_feedback"], 0)

    def test_read_does_not_log_query(self):
        self.put()
        self.h.recall("raw value xyzzy")
        self.assertNotIn("xyzzy", " ".join(self.h.db.iterdump()))
        self.assertNotIn("playbook", str(self.h.history()))

    def test_control_characters_and_other_bad_values(self):
        for note in ("  ", "\x1b[1mhi", "\ud800", "a" * 501, 3):
            self.assertRaises(HabitatError, self.h.feedback, note)
        self.assertRaises(HabitatError, self.h.history, -2)
        self.assertIsInstance(self.h.db, sqlite3.Connection)
