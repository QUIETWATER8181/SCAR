import unittest
from copy import deepcopy

from reference.audit import wire
from reference.core import Document
from reference.engine import full_audit


def linked_sound(**options):
    return Document(
        {"a": {"duration": 4}, "b": {"duration": 8},
         "clip": {"assetId": "a", "start": 5}, "cut": {"at": 10}},
        [dict(id="tail", mode="ended", severity="error", item="playback", boundary="cut")],
        observations={"playback": {"start": ["get", "clip", "start"],
                                   "end": ["add", ["get", "clip", "start"],
                                           ["div", ["via", "clip", "assetId", "duration"],
                                            ["get", "clip", "speed", 1]]]}},
        infer=True, **options)


def api(doc, patch, *, preview=False):
    action = doc.preview if preview else doc.write
    return action("agent:x", doc.read(list(patch)), patch)


class IncrementalAudit(unittest.TestCase):
    def test_proposal_does_not_rebind_rejected_links(self):
        d = linked_sound(guard=True, audit_mode="verify")
        state = d.state()
        patch = {"clip": {"assetId": "b", "start": 5}}
        preview = api(d, patch, preview=True)
        self.assertEqual(preview["code"], "BOUNDARY_REGRESSION")
        self.assertEqual(preview["audit"]["triggers"], {"tail": [["clip", "assetId"]]})
        self.assertEqual(preview["effects"][0]["after"]["evidence"]["overBy"], 3)
        self.assertEqual(d.state(), state)
        self.assertEqual(d.events(), [])
        self.assertIsNone(d.undo())
        event = api(d, patch)
        self.assertEqual(preview["effects"], event["effects"])
        self.assertEqual(d.state(), state)
        self.assertEqual(len(d.events()), 1)
        self.assertIsNone(d.undo())
        self.assertIn(["a", "duration"], d.explain("tail")["reads"])
        self.assertNotIn(["b", "duration"], d.explain("tail")["reads"])
        self.assertEqual(api(d, {"b": {"duration": 9}}, preview=True)["audit"]["evaluated"], 0)
        self.assertFalse(api(d, {"a": {"duration": 6}})["ok"])

    def test_committed_retarget_rebinds_even_when_value_equal(self):
        d = linked_sound(audit_mode="verify")
        api(d, {"b": {"duration": 4}})
        event = api(d, {"clip": {"assetId": "b", "start": 5}})
        self.assertEqual(event["effects"], [])
        self.assertEqual(api(d, {"a": {"duration": 12}}, preview=True)["audit"]["evaluated"], 0)
        self.assertEqual(api(d, {"b": {"duration": 6}})["effects"][0]["kind"], "introduced")
        self.assertEqual(d.undo()["effects"][0]["kind"], "resolved")
        d.undo()
        self.assertEqual(d.read(["clip"]).scope, {"a", "clip", "cut"})
        self.assertIn(["a", "duration"], d.explain("tail")["reads"])
        self.assertEqual(api(d, {"a": {"duration": 6}})["effects"][0]["kind"], "introduced")

    def test_missing_unavailable_reappears(self):
        d = linked_sound(audit_mode="verify")
        self.assertEqual(api(d, {"a": None})["effects"][0]["kind"], "lostCoverage")
        self.assertEqual(d.explain("tail")["result"]["code"], "UNVERIFIED")
        self.assertIn("a", d.read(["clip"]).dependencies.missing)
        self.assertEqual(api(d, {"a": {"duration": 3}})["effects"][0]["kind"], "verified")
        event = api(d, {"clip": {"assetId": "a", "start": 5, "speed": 0}})
        self.assertEqual(event["effects"][0]["kind"], "lostCoverage")
        self.assertIn("undefined div", wire(d.explain("tail")))
        restored = d.restore({"clip": {"assetId": "a", "start": 1}, "a": {"duration": 2}, "cut": {"at": 3}})
        self.assertEqual(restored["effects"][0]["kind"], "verified")

    def test_preview_not_a_ticket(self):
        d = linked_sound(guard=True)
        v = d.read(["clip"])
        patch = {"clip": {"assetId": "a", "start": 4}}
        self.assertTrue(d.preview("agent:a", v, patch)["ok"])
        self.assertTrue(api(d, {"cut": {"at": 9}})["ok"])
        self.assertEqual(d.write("agent:a", v, patch)["code"], "STALE_REV")
        self.assertEqual(d.state()["rev"], 1)

    def test_field_granularity_and_numeric_types(self):
        d = Document({"a": {"x": False}, "b": {"x": False}}, [
            dict(id="typed", mode="continuous", left="a", right="b", field="x"),
            dict(id="other", mode="changed", left="a", right="b", field="z")])
        p = api(d, {"a": {"x": False, "text": "hello"}}, preview=True)
        self.assertEqual(p["audit"]["evaluated"], 0)
        p = api(d, {"a": {"x": 0}}, preview=True)
        self.assertEqual(p["audit"]["rules"], ["typed"])
        self.assertEqual(p["effects"][0]["kind"], "introduced")
        self.assertEqual(api(d, {"a": {"x": None}})["effects"][0]["after"]["evidence"]["left"], None)
        self.assertNotIn("left", api(d, {"a": {}})["effects"][0]["after"]["evidence"])

    def test_projection_is_read_only_and_isolated(self):
        d = linked_sound()
        with self.assertRaises(ValueError):
            api(d, {"playback": {}})
        with self.assertRaises(ValueError):
            d.restore({"playback": {}})
        ex = d.explain("tail")
        ex["result"]["code"] = "STAGNATION"
        ex["rule"]["item"] = "changed"
        self.assertEqual(d.explain("tail")["result"]["code"], "OK")
        self.assertEqual(d.explain("tail")["rule"]["item"], "playback")

    def test_bad_config_rejected_before_first_read(self):
        r = [dict(id="x", mode="continuous", left="x", right="y", field="v")]
        for obs in ({"x": {"v": ["eval", "abc"]}}, {"x": {"v": ["get", "x", "v"]}},
                    {"x": {"w": 1}}, {"x": {"v": ["add", 1]}}, {"x": {"v": ["get", "", "v"]}}):
            with self.subTest(obs=obs), self.assertRaises(ValueError):
                Document({}, r, observations=obs)
        with self.assertRaises(ValueError):
            Document({"x": {}}, r, observations={"x": {"v": 1}})
        with self.assertRaises(ValueError):
            Document({"a": {1: "x"}})
        with self.assertRaises(ValueError):
            Document({}, [dict(id="r", mode="ended", item="a")])

    def test_projection_ops(self):
        ops = {"add": (1, 2, 3), "sub": (3, 2, 1), "mul": (2, 3, 6), "div": (2, 4, .5),
               "max": (2, 4, 4), "min": (2, 4, 2), "wrap": (-2, 360, 358)}
        rule = dict(id="cmp", left="source", right="expected", field="z", mode="continuous")
        for op, (x, y, z) in ops.items():
            obs = {"source": {"z": [op, x, y]}, "expected": {"z": ["abs", -z]}}
            self.assertEqual(full_audit({}, [rule], obs)["cmp"]["code"], "OK")

    def test_internal_event_and_inputs_do_not_alias_callers(self):
        initial = {"a": {"n": [1]}, "b": {"n": [1]}}
        d = Document(initial, [dict(id="c", mode="continuous", left="a", right="b", field="n")])
        edit = {"a": {"n": [3]}}
        event = api(d, edit)
        initial["a"]["n"].append(2)
        edit["a"]["n"].append(6)
        for client_event in (event, d.events()[0]):
            client_event["patch"]["a"]["n"].append(0)
            client_event["effects"][0]["before"]["evidence"]["left"].append(0)
            client_event["effects"][0]["after"]["evidence"]["left"].append(0)
        d.state()["elements"]["a"]["n"].append(4)
        d.state()["checks"]["c"]["evidence"]["left"].append(9)
        self.assertEqual(d.explain("c")["result"]["evidence"]["left"], [3])
        self.assertEqual(d.events()[0]["patch"]["a"]["n"], [3])
        self.assertEqual(d.events()[0]["effects"][0]["before"]["evidence"]["left"], [1])
        d.undo()
        self.assertEqual(d.state()["elements"]["a"]["n"], [1])
        self.assertEqual(d.events()[0]["effects"][0]["after"]["evidence"]["left"], [3])

    def test_guard_rejection_no_leak(self):
        d = linked_sound(guard=True)
        patch = {"a": {"duration": 9}}
        preview = api(d, patch, preview=True)
        before = deepcopy(d.state())
        preview["effects"][0]["before"]["evidence"]["at"] = -1
        self.assertEqual(d.state(), before)
        patch["cut"] = {"at": 14}
        self.assertTrue(api(d, patch)["ok"])
        self.assertEqual(d.explain("tail")["result"]["evidence"]["end"], 14)
