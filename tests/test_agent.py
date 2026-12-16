import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from reference.agent import Session, serve
from reference.audit import wire

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.session = Session(EXAMPLES / "timeline.json", project=True)
        self.expect = self.session.handle({"op": "describe"})["source"]

    def ask(self, op, **kwargs):
        return self.session.handle(dict(op=op, expect=self.expect, **kwargs))

    def test_bounded_and_scoped(self):
        result = self.ask("read", ids=["ring", "open"], fields=["frames", "tail"])
        self.assertTrue(result["meta"]["partial"])
        self.assertEqual(result["rows"], [{"id": "ring", "value": {"tail": 2}},
                                          {"id": "open", "value": {"frames": 120}}])
        self.assertEqual(self.ask("read", ids=["absent"])["rows"][0]["value"], None)
        page = self.ask("context", ids=["ring"], budget=640)
        self.assertLessEqual(len(wire(page).encode()), 640)
        self.assertEqual(page["rows"][0]["id"], "ring")
        self.assertIsNotNone(page["next"])
        with self.assertRaises(ValueError):
            self.ask("impact", ids=["ring"], cursor=page["next"])
        self.assertIn("bell", [r["id"] for r in self.ask("context", ids=["ring"])["rows"]])
        self.assertIn("ring", [r["id"] for r in self.ask("impact", ids=["bell"])["rows"]])

    def test_review_does_not_write_or_accept_overrides(self):
        change = {"open": {"frames": 100}}
        result = self.ask("preview", changes=change)
        self.assertFalse(result["rows"][0]["value"]["wouldAccept"])
        self.assertTrue(result["rows"][0]["value"]["alternative"])
        self.assertEqual(self.ask("audit")["count"], 0)
        explanation = self.ask("explain", id="end/ring")
        self.assertIn(["bell", "frames"], explanation["rows"][0]["value"]["reads"])
        self.assertEqual(self.session.doc.events(), [])
        for args in ({"who": "user:owner"}, {"approval": "user:x"}, {"path": "x"}):
            with self.assertRaises(ValueError):
                self.ask("preview", changes=change, **args)
        with self.assertRaises(ValueError):
            self.ask("write", changes=change)

    def test_real_process_json_lines(self):
        reqs = [{"op": "describe"}, {"op": "read", "ids": ["title"]},
                {"op": "audit", "expect": self.expect}, {"op": "write"}]
        raw = b"\n".join(wire(q).encode() for q in reqs) + b"\n"
        data = subprocess.check_output([sys.executable, "-m", "reference.agent",
                                        str(EXAMPLES / "timeline.json"), "--project"], input=raw)
        replies = [json.loads(x) for x in data.splitlines()]
        self.assertEqual(len(replies), 4)
        self.assertTrue(replies[0]["rows"][0]["value"]["readOnly"])
        self.assertIn("error", replies[1])
        self.assertEqual(replies[2]["count"], 0)
        self.assertIn("error", replies[3])

    def test_malformed_lines_do_not_end_session(self):
        out = io.BytesIO()
        serve(self.session, io.BytesIO(b'xxx\n{"op":"map","op":"preview"}\n{"op":"audit","expect":null}\n'
                                      b'{"op":"describe"}\n'), out)
        results = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(len(results), 4)
        self.assertTrue(all("error" in x for x in results[:3]))
        self.assertIn("rows", results[3])

    def test_changed_input_rejects_then_reloads(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "source.csv"
            p.write_bytes(b"sku,101\n")
            s = Session(p)
            v = s.handle({"op": "search", "query": "sku"})
            p.write_bytes(b"sku,102\n")
            with self.assertRaises(ValueError):
                s.handle({"op": "read", "ids": ["row:1"], "expect": v["source"]})
            now = s.handle({"op": "search", "query": "102"})
            self.assertNotEqual(now["source"], v["source"])
            self.assertEqual(now["count"], 1)

    def test_document_profile(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "mini.json"
            p.write_bytes(b'{"elements":{"x":{"v":2}}}')
            s = Session(p, project=True)
            v = s.handle({"op": "preview", "expect": s.source, "changes": {"x": {"v": 3}}})
            self.assertTrue(v["rows"][0]["value"]["wouldAccept"])
            with self.assertRaises(ValueError):
                s.handle({"op": "context", "expect": s.source, "ids": ["x"]})
