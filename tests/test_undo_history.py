from copy import deepcopy
import json
import random
import unittest

from reference.core import Document


class UndoHistory(unittest.TestCase):
    def test_randomized_stack_matches_full_snapshots(self):
        for seed in range(6):
            rng = random.Random(seed)
            live = {key: {"v": v} for v, key in enumerate("zyx")}
            doc = Document(live, infer=True, audit_mode="verify")
            stack = []
            for i in range(300):
                coin = rng.random()
                if stack and coin < .26:
                    live = stack.pop()
                    self.assertTrue(doc.undo()["ok"])
                elif coin < .36:
                    stack.append(deepcopy(live))
                    order = list(live)
                    rng.shuffle(order)
                    live = {k: live[k] for k in order[:rng.randint(0, len(order))]}
                    doc.restore(live)
                else:
                    keys = rng.sample(list("abcdefghxyz"), rng.randint(1, 4))
                    patch = {k: None if rng.random() < .35 else {"list": [i, k]} for k in keys}
                    result = doc.write("agent:x", doc.read(keys), patch)
                    if result["ok"]:
                        stack.append(deepcopy(live))
                        for k, value in patch.items():
                            if value is None:
                                live.pop(k, None)
                            else:
                                live[k] = deepcopy(value)
                        patch.clear()
                self.assertEqual(json.dumps(doc.state()["elements"]), json.dumps(live))
            while stack:
                self.assertTrue(doc.undo()["ok"])
                self.assertEqual(json.dumps(doc.state()["elements"]), json.dumps(stack.pop()))
            self.assertIsNone(doc.undo())

    def test_edit_storage_scales_with_touched_values(self):
        d = Document({str(k): {"t": 0} for k in range(5000)})
        for i in range(1, 51):
            d.write("agent:x", d.read(["2"]), {"2": {"t": i}})
        self.assertEqual(sum(len(frame.rows) for frame in d._undo), 50)
        self.assertTrue(all(frame.order is None and frame.snapshot is None for frame in d._undo))
        for i in reversed(range(50)):
            self.assertEqual(d.undo()["patch"]["2"]["t"], i)

    def test_intervening_ownership_and_delete(self):
        d = Document({"a": {}, "b": {}, "c": {}})
        d.write("user:x", d.read(), {"b": None, "z": {"v": 1}})
        d.handover("user:x", "b", "user:y")
        d.undo()
        self.assertEqual(list(d.state()["elements"]), ["a", "b", "c"])
        self.assertEqual(d.state()["owners"]["b"], "user:y")
        self.assertEqual(d.state()["lastChanged"]["z"], 3)
