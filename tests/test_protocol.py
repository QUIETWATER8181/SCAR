import json
from importlib.util import find_spec
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from reference.audit import audit, wire
from reference.core import Document
from reference.context import size


class Protocol(unittest.TestCase):
    def test_vectors(self):
        path = Path(__file__).resolve().parents[1] / "conformance/cases/transitions.json"
        vectors = json.loads(path.read_text(encoding="utf8"))
        self.assertGreaterEqual(len(vectors), 15)
        for case in vectors:
            with self.subTest(name=case["name"]):
                d, bases = Document(**case["given"]), {}
                for step in case["steps"]:
                    if "read" in step:
                        name = step.pop("read")
                        bases[name] = d.read(**step)
                        continue
                    expected = step.pop("expect")
                    if "write" in step:
                        result = d.write(step.pop("who", "agent:a"), bases[step.pop("write")], **step)
                    elif "undo" in step:
                        self.assertEqual(step, {"undo": True})
                        result = d.undo()
                    elif "restore" in step:
                        result = d.restore(step.pop("restore"))
                        self.assertFalse(step)
                    else:
                        result = d.handover(key=step.pop("handover"), **step)
                    self.assertEqual(d.events()[-1], result)
                    state = d.state()
                    self.assertEqual(state["rev"], result["rev"])
                    actual = dict(result, elements=state["elements"], owners=state["owners"],
                                  effectKinds=[x["kind"] for x in result.get("effects", [])],
                                  checks={k: v["code"] for k, v in state["checks"].items()})
                    for key, val in expected.items():
                        self.assertEqual(wire(actual[key]), wire(val), key)

    def test_simultaneous_writers(self):
        d = Document({})
        view = d.read(["a"])
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda i: d.write("agent:a", view, {"a": {"v": i}}), range(32)))
        self.assertEqual(sum(x["ok"] for x in results), 1)
        self.assertEqual([x["seq"] for x in d.events()], list(range(1, 33)))
        self.assertEqual(d.state()["rev"], 1)

    def test_read_basis_cannot_be_edited_accidentally(self):
        d = Document({})
        v = d.read(query="x")
        with self.assertRaises(AttributeError):
            v.scope = set()
        with self.assertRaises(AttributeError):
            v.rev = 100

    def test_delete_recreate_and_multiple_views(self):
        d = Document({"a": {}})
        old = d.read(["a"])
        d.write("agent:a", old, {"a": None})
        self.assertTrue(d.read(since=0).page()["rows"][0]["value"]["removed"])
        d.write("agent:a", d.read(["a"]), {"a": {}})
        result = d.write("agent:a", [old, d.read(["b"])], {"b": {}})
        self.assertEqual(result["code"], "STALE_REV")

    def test_cross_document_and_mutation(self):
        d = Document({"a": {}})
        with self.assertRaises(ValueError):
            d.write("agent:a", Document({}).read(), {"b": {}})
        result = d.write("agent:a", d.read(), {"a": {"x": 1}})
        result["patch"]["a"]["x"] = 99
        self.assertEqual(d.events()[0]["patch"]["a"]["x"], 1)
        self.assertEqual(d.state()["elements"]["a"]["x"], 1)

    def test_focus_ties_budget_and_token_limit(self):
        from reference.context import focus
        d = {"a": {"text": "ocean one"}, "b": {"text": "ocean two"}}
        self.assertEqual(focus(d, "src", "ocean")["topTies"], 2)
        self.assertEqual(focus(d, "src", "ocean")["kind"], "search")
        self.assertEqual(focus(d, "src", "one")["kind"], "focus")
        self.assertEqual(focus(d, "src", "none")["count"], 0)
        d["a"]["text"] *= 200
        p = focus(d, "src", "one", 700)
        self.assertEqual(p["kind"], "search")
        self.assertLessEqual(size(wire(p)), 700)
        if find_spec("tiktoken"):
            import tiktoken
            count = lambda s: len(tiktoken.get_encoding("o200k_base").encode_ordinary(s))
            self.assertLessEqual(count(wire(focus(d, "src", "one", 160, measure=count))), 160)

    def test_resume_unicode(self):
        obj = {"text": '中🌊"\n' * 400}
        d = Document({"id": obj})
        v = d.read(["id"])
        p = v.page(300)
        first = p["next"]
        chunks = []
        while True:
            self.assertLessEqual(size(wire(p)), 300)
            part = p["rows"][0]
            self.assertEqual(part["offset"], len("".join(chunks)))
            chunks.append(part["fragment"])
            if not p["next"]:
                break
            p = v.page(300, p["next"])
        self.assertEqual(json.loads("".join(chunks)), obj)
        d.write("user:a", v, {"id": {}})
        with self.assertRaises(ValueError):
            d.read(["id"]).page(300, first)
        with self.assertRaises(ValueError):
            v.page(2)

    def test_absence_and_search(self):
        d = Document({"a": {"text": "Hello ocean"}, "b": {"title": "Ocean"}})
        self.assertIsNone(d.read(["absent"]).page()["rows"][0]["value"])
        search = d.read(query="ocean")
        self.assertEqual(search.page()["rows"][0]["id"], "b")
        d.write("agent:a", search, {"c": {"title": "Ocean"}})
        self.assertEqual(d.write("agent:a", search, {"a": {}})["code"], "STALE_REV")

    def test_tolerance_and_missing(self):
        rule = dict(id="r", mode="continuous", field="x", left="a", right="b", epsilon=0.5)
        def code(obj):
            return audit(obj, [rule])["r"]["code"]
        self.assertEqual(code({"a": {"x": 0}, "b": {"x": 0.5}}), "OK")
        self.assertEqual(code({"a": {"x": False}, "b": {"x": 0}}), "UNDER_CARRY")
        self.assertEqual(code({"a": {"x": None}}), "UNDER_CARRY")
        self.assertEqual(code({}), "UNVERIFIED")
        with self.assertRaises(ValueError):
            audit({}, [rule, rule])

    def test_interval_start_is_not_residue(self):
        r = dict(id="r", mode="ended", item="a", boundary="b")
        self.assertEqual(audit({"a": {"start": 3, "end": 7}, "b": {"at": 3}}, [r])["r"]["code"], "OK")
