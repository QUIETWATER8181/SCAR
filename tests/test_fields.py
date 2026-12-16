import json
from pathlib import Path
import tempfile
import unittest

from reference import Document, Journal
from reference.agent import Session


class FieldEdits(unittest.TestCase):
    def setUp(self):
        self.data = {
            "clip": {"sourceId": "source", "points": [[{"x": 3, "y": 4}]],
                     "style": {"key.with/slash": False}, "bulk": "never-send-this-" * 500},
            "source": {"n": 5}, "other": {"v": 0},
        }
        self.paths = {"x": {"id": "clip", "path": ["points", 0, 0, "x"]},
                      "old": {"id": "clip", "path": ["style", "key.with/slash"]},
                      "new": {"id": "clip", "path": ["style", "new"]}}
        self.edits = {"x": {"set": 42}, "old": {"remove": True}, "new": {"set": None}}

    def test_merge_and_undo(self):
        d = Document(self.data, infer=True)
        s = d.select(self.paths)
        self.assertEqual(s.scope, {"source", "clip"})
        self.assertNotIn("never-send", json.dumps(s.page()))
        self.assertFalse(s.page()["rows"][0]["value"]["present"])
        preview = d.preview_fields("agent:x", s, self.edits)
        self.assertTrue(preview["ok"])
        self.assertNotIn("never-send", json.dumps(preview))
        self.assertEqual(d.events(), [])
        e = d.write_fields("agent:x", s, self.edits)
        self.assertEqual(e["patch"]["clip"]["style"], {"new": None})
        self.assertEqual(e["patch"]["clip"]["points"][0][0], {"x": 42, "y": 4})
        self.assertEqual(e["patch"]["clip"]["bulk"], self.data["clip"]["bulk"])
        d.undo()
        self.assertEqual(d.state()["elements"], self.data)

    def test_unchanged_projection_still_catches_full_row_change(self):
        d = Document(self.data, infer=True)
        s = d.select(self.paths)
        d.write("agent:b", d.read(["clip"]), {"clip": {**self.data["clip"], "bulk": "different"}})
        self.assertEqual(d.write_fields("agent:x", s, self.edits)["code"], "STALE_REV")
        self.assertEqual(d.state()["elements"]["clip"]["bulk"], "different")

    def test_extra_dependencies_foreign_and_pending(self):
        d = Document(self.data, infer=True)
        s = d.select(self.paths)
        old = d.read(["other"])
        d.write("user:x", old, {"other": {}})
        self.assertEqual(d.write_fields("agent:a", s, self.edits, reads=[old])["code"], "STALE_REV")
        self.assertEqual(d.write_fields("agent:a", s, self.edits, pending=["source"])["code"], "BUSY")
        self.assertTrue(d.write_fields("user:x", s, self.edits)["ok"])
        self.assertEqual(d.write_fields("agent:a", s, self.edits)["code"], "FOREIGN_OWNER")
        with self.assertRaises(ValueError):
            Document(self.data).write_fields("agent:x", s, self.edits)

    def test_aliased_siblings_remain_independent(self):
        point = {"x": 1}
        d = Document({"e": {"values": [point, point]}})
        s = d.select({"ax": {"id": "e", "path": ["values", 0, "x"]}})
        d.write_fields("agent:x", s, {"ax": {"set": 8}})
        self.assertEqual(d.state()["elements"]["e"]["values"], [{"x": 8}, {"x": 1}])

    def test_overlap_invalid_path_and_delete(self):
        d = Document(self.data)
        for path in ([], ["" ,1], ["points", -1], ["points", False], ["points", 30], ["points", "0"]):
            with self.assertRaises(ValueError):
                d.select({"x": {"id": "clip", "path": path}})
        for path in (["style"], ["style", "new"]):
            with self.assertRaises(ValueError):
                d.select({**self.paths, "dup": {"id": "clip", "path": path}})
        with self.assertRaises(ValueError):
            d.select({"z": {"id": "clip", "path": ["points", 0]}}).expand({"z": {"remove": True}})
        for malformed in ({"q": {"set": 3}}, {"new": {"remove": True}}, {"old": {"remove": 1}},
                          {"x": {"remove": True, "set": 1}}):
            with self.assertRaises(ValueError):
                d.write_fields("agent:x", d.select(self.paths), malformed)
        self.assertEqual(d.events(), [])

    def test_agent_and_journal_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            f = tmp / "project.json"
            f.write_text(json.dumps({"elements": self.data}))
            session = Session(f, project=True)
            for op in ("select", "preview-fields"):
                req = dict(op=op, expect=session.source, paths=self.paths)
                if op == "preview-fields":
                    req["changes"] = self.edits
                reply = session.handle(req)
                self.assertNotIn("never-send", json.dumps(reply))
            self.assertEqual(session.doc.state()["rev"], 0)
            db = tmp / "fields.db"
            with Journal.create(db, self.data, infer=True) as j:
                s = j.select(self.paths)
                self.assertTrue(j.preview_fields("agent:x", s, self.edits)["ok"])
                j.write_fields("agent:x", s, self.edits)
            with Journal(db) as j:
                self.assertEqual(j.select({"x": self.paths["x"]}).page()["rows"][0]["value"]["value"], 42)
                j.undo()
                self.assertEqual(j.state()["elements"], self.data)
