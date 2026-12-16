import unittest
from importlib.util import find_spec

from reference.core import Document
from reference.dependencies import Graph


class Inference(unittest.TestCase):
    def setUp(self):
        self.objects = {"source": {"gain": 1}, "group": {"inputIds": ["source"]},
                        "caption": {"parentId": "group"}, "other": {}}

    def test_nested_implicit_read_rejects_without_payload_expansion(self):
        d = Document(self.objects, infer=True)
        v = d.read(["caption"])
        self.assertEqual(v.page()["count"], 1)
        self.assertEqual(v.scope, {"caption", "group", "source"})
        d.write("user:u", d.read(["source"]), {"source": {"gain": 2}})
        e = d.write("agent:a", v, {"caption": {"parentId": "group", "x": 2}})
        self.assertEqual(e["code"], "STALE_REV")
        self.assertEqual(e["staleIds"], ["source"])

    def test_independent_change_and_candidate_reference(self):
        d = Document(self.objects, infer=True)
        v = d.read(["caption"])
        d.write("user:u", d.read(["other"]), {"other": {"n": 1}})
        rejected = d.write("agent:a", v, {"caption": {"assetId": "other"}})
        self.assertEqual(rejected["code"], "STALE_REV")
        self.assertTrue(d.write("agent:a", v, {"caption": {"parentId": "group", "x": 5}})["ok"])

    def test_dynamic_and_unresolved_require_global_revision(self):
        for sample in ({"script": "other()"}, {"$ref": "missing"}, {"draw": ""}, {"assetId": 4}):
            with self.subTest(sample=sample):
                d = Document({"a": sample}, infer=True)
                v = d.read(["a"])
                self.assertIsNone(v.scope)
                d.write("user:u", d.read(), {"other": {}})
                e = d.write("agent:a", v, {"a": {}})
                self.assertTrue(e["globalReasons"])
                self.assertEqual(e["code"], "STALE_REV")

    def test_rule_sides_and_undo(self):
        d = Document(self.objects, rules=[dict(id="pair", left="caption", right="other",
                                             field="x", mode="changed")], infer=True)
        v = d.read(["other"])
        self.assertEqual(v.scope, set(self.objects))
        d.write("agent:a", v, {"caption": {}})
        self.assertEqual(d.read(["other"]).scope, {"caption", "other"})
        d.undo()
        self.assertEqual(d.read(["other"]).scope, set(self.objects))

    def test_cycle_and_reverse(self):
        g = Graph({"a": {"$ref": "b"}, "b": {"dependsOn": ["b", "a"]}, "c": {"maskId": "a"}})
        self.assertEqual(g.closure(["b"]).ids, {"a", "b"})
        self.assertEqual(g.closure(["b"], downstream=True).ids, {"a", "b", "c"})

    def test_ambiguous_key(self):
        g = Graph({"key:a": {}, "a": {}, "b": {"sourceId": "a"}})
        self.assertTrue(g.closure(["b"]).reasons)

    def test_hidden_link_control(self):
        from reference.experiment import comparisons
        results = {row["name"]: row for row in comparisons()}
        self.assertTrue(results["hidden-link"]["inferred"])
        self.assertFalse(results["hidden-link"]["mapped"])
        self.assertTrue(results["upstream"]["target"])
        self.assertFalse(results["upstream"]["declared"])
        self.assertFalse(results["unrelated"]["document"])
        self.assertTrue(results["new-overrun"]["declared"])
        self.assertEqual(results["new-overrun"]["reason"], "BOUNDARY_REGRESSION")
        for row in results.values():
            self.assertEqual(row["mapped"], row["expected"])

    def test_legacy_default(self):
        d = Document(self.objects)
        self.assertEqual(d.read(["caption"]).scope, {"caption"})

    @unittest.skipUnless(find_spec("openpyxl"), "openpyxl")
    def test_static_xlsx_transitive_ranges(self):
        import io
        import openpyxl
        from reference.files import project_bytes
        b = openpyxl.Workbook()
        b.active.title = "Input 1"
        for n in range(3):
            b.active.append([n])
        s = b.create_sheet("Summary")
        s["A4"] = "=SUM('Input 1'!$A$1:A3)"
        s["A5"] = "=A4*2"
        s["A6"] = '=INDIRECT("A"&4)'
        s["A7"] = "=SUM(A:A)"
        s["A8"] = "=SUM(A1:A80000)"
        f = io.BytesIO()
        b.save(f)
        graph = Graph(project_bytes(".xlsx", f.getvalue()))
        got = graph.closure(["sheet:2:5"])
        self.assertFalse(got.reasons)
        self.assertEqual(got.ids, {"sheet:2:5", "sheet:2:4", "sheet:1:1", "sheet:1:2", "sheet:1:3"})
        for i in (6, 7, 8):
            self.assertTrue(graph.closure([f"sheet:2:{i}"]).reasons)
