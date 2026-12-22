import json
import tempfile
import unittest
from pathlib import Path

from zhixing_habitat import Habitat, HabitatError

ITEM = dict(key="method", title="Paperwork", body="Read current source", source="manual")


class NotesTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = Path(d.name)
        self.doc = self.folder / "note.md"
        Habitat.init(self.folder)
        self.h = self.enterContext(Habitat(self.folder))

    def write(self, rows):
        self.doc.write_text(
            "Outside content umbrella\n```zhixing\n" + json.dumps(rows) + "\n```\n", encoding="utf8"
        )

    def test_surgical_and_repeatable(self):
        self.write([ITEM])
        first = self.h.sync_note("note.md")
        self.assertFalse(self.h.sync_note("note.md")["cards"][0]["changed"])
        self.assertNotIn("umbrella", " ".join(self.h.db.iterdump()))
        self.write([ITEM | {"body": "Revised"}])
        self.assertFalse(self.h.recall("paperwork")["cards"])
        second = self.h.sync_note("note.md")
        self.assertGreater(second["epoch"], first["epoch"])
        self.assertEqual(self.h.recall("paperwork")["cards"][0]["body"], "Revised")

    def test_refuse_takeover_and_revival(self):
        self.write([ITEM])
        self.h.sync_note("note.md")
        (self.folder / "other.md").write_bytes(self.doc.read_bytes())
        self.assertRaises(HabitatError, self.h.sync_note, "other.md")
        self.h.retire("method", if_rev=1)
        self.assertRaises(HabitatError, self.h.sync_note, "note.md")

    def test_bad_notes(self):
        for rows in (
            [],
            [ITEM, ITEM],
            [ITEM | {"watch": "elsewhere"}],
            [ITEM, {}],
            [ITEM | {"if_rev": 0}],
        ):
            self.write(rows)
            self.assertRaises(HabitatError, self.h.sync_note, "note.md")
        self.doc.write_text("plain text")
        self.assertRaises(HabitatError, self.h.sync_note, "note.md")
        self.assertRaises(HabitatError, self.h.sync_note, "../note.md")
        self.assertFalse(self.h.cards()["cards"])

    def test_review_never_destroys_notes(self):
        self.write([ITEM, ITEM | {"key": "another", "title": "other", "body": "blank"}])
        epoch = self.h.sync_note("note.md")["epoch"]
        self.h.observe(case="first", split="check", query="paperwork", want=["method"], epoch=epoch)
        triage = self.h.triage()
        self.assertEqual(triage["groups"]["supported"], ["method"])
        self.assertEqual(triage["groups"]["untested"], ["another"])
        self.h.observe(
            case="conflict", split="check", query="paperwork unexpected", want=[], epoch=epoch
        )
        self.assertEqual(self.h.triage()["groups"]["review"], ["method"])
        self.assertEqual(self.h.status()["live"], 2)
        self.doc.unlink()
        self.assertEqual(len(self.h.triage()["excluded"]), 2)
