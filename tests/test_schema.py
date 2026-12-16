from pathlib import Path
import json
import tempfile
import unittest

from reference import Document, Journal
from reference.agent import Session
from reference.index import Index
from reference.schema import inventory


class Coverage(unittest.TestCase):
    def setUp(self):
        self.path = Path(__file__).resolve().parents[1] / "examples" / "private-link.json"
        self.opts = json.loads(self.path.read_bytes())
        self.opts.pop("profile")

    def test_unknown_relation_and_disjoint_control(self):
        for change in ("price", "notes"):
            for mode in ("permissive", "conservative", "registered"):
                options = dict(self.opts)
                if mode == "permissive":
                    options.pop("literal_fields")
                elif mode == "registered":
                    options["link_fields"] = ["pullFrom"]
                d = Document(**options, audit_mode="verify")
                basis = d.read(["label"])
                patch = {"price": {"value": 70}} if change == "price" else {"notes": {"text": "edited"}}
                d.write("user:x", d.read(), patch)
                event = d.write("agent:x", basis, {"label": {"pullFrom": "price", "text": "$60"}})
                should_pass = mode == "permissive" or (mode == "registered" and change == "notes")
                self.assertEqual(event["ok"], should_pass, (change, mode))
                if mode == "conservative":
                    self.assertIn("label: unclassified field pullFrom", event["globalReasons"])
                    self.assertIsNone(event["readIds"])
                elif mode == "registered":
                    self.assertEqual(event["readIds"], ["label", "price"])

    def test_unknown_candidate_forces_recheck(self):
        d = Document({"a": {}, "b": {}}, infer=True, literal_fields=["payload"], audit_mode="verify")
        basis = d.read(["a"])
        d.write("agent:b", d.read(["b"]), {"b": {"payload": 23}})
        result = d.write("agent:a", basis, {"a": {"payload": [{"outside": "b"}]}})
        self.assertEqual(result["code"], "STALE_REV")
        self.assertIn("a: unclassified field outside", result["globalReasons"])
        self.assertEqual(d.read(["a"]).scope, {"a"})

    def test_declarations_never_override_dynamic_or_reference_fields(self):
        for bad in (["assetId"], ["query"], ["dependsOn"], [False], "oops"):
            with self.assertRaises(ValueError):
                Document({}, infer=True, literal_fields=bad)
        with self.assertRaises(ValueError):
            Document({}, literal_fields=[])
        with self.assertRaises(ValueError):
            Document({}, infer=True, link_fields=["pullFrom"], literal_fields=["pullFrom"])

    def test_inventory_flags_a_coincidence_without_promoting_it(self):
        d = Document({"v": {"text": "another", "guess": "another"}, "another": {}},
                     infer=True, literal_fields=["text"])
        rows = inventory(d.state()["elements"], d._graph)
        self.assertEqual(rows["guess"]["review"], "possible reference")
        self.assertEqual(rows["text"]["role"], "literal")
        self.assertNotIn("review", rows["text"])
        self.assertNotIn("another", d.read(["v"]).dependencies.ids)
        self.assertIsNone(d.read(["v"]).scope)

    def test_agent_advertises_no_values(self):
        s = Session(self.path, project=True)
        p = s.handle({"op": "schema", "expect": s.source})
        self.assertEqual(p["meta"]["unknown"], 1)
        self.assertEqual(p["rows"][0]["id"], "pullFrom")
        self.assertNotIn("draft", json.dumps(p))
        self.assertNotIn('"price"', json.dumps(p))
        context = s.handle({"op": "context", "ids": ["label"], "expect": s.source})
        self.assertTrue(context["meta"]["globalRead"])

    def test_journal_and_index_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "persist.db"
            with Journal.create(p, **self.opts):
                pass
            with Journal(p) as j:
                self.assertIsNone(j.read(["label"]).scope)
            with Index(Path(tmp) / "index.db") as index:
                index.sync({"x": self.path})
                scope = index.scope(["x#key:elements"], literal_fields=["value"])
                self.assertTrue(scope["globalRead"])
                self.assertTrue(any("pullFrom" in msg for msg in scope["reasons"]))
