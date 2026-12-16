"""Run portable fixtures and generated histories in Python and JavaScript."""
import argparse
import json
from pathlib import Path
import random
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from reference.audit import wire
from reference.core import Document


def run_case(case):
    d = Document(**case["given"])
    views, trace = {}, []
    for s in case["steps"]:
        if "read" in s:
            views[s["read"]] = d.read(s["ids"])
            continue
        if "write" in s:
            name = s["write"]
            v = [views[k] for k in name] if isinstance(name, list) else views[name]
            event = d.write(s.get("who", "agent:a"), v, s["patch"],
                            approval=s.get("approval"), pending=s.get("pending", ()))
        elif s.get("undo"):
            event = d.undo()
        elif "restore" in s:
            event = d.restore(s["restore"])
        else:
            event = d.handover(s["who"], s["handover"], s.get("to"))
        trace.append(dict(event=event, state=d.state()))
    return {"name": case["name"], "trace": trace}


def generated(seed, steps):
    rng = random.Random(seed)
    ids = ["a", "b", "c", "🌐", "中", "__proto__", "constructor", "end"]
    given = dict(elements={"a": {"x": 1}, "b": {"x": 1}, "c": {"at": 2},
                           "end": {"start": 0, "end": 2}},
                 rules=[
                     dict(id="pair", mode="continuous", left="a", right="b", field="x", epsilon=.125),
                     dict(id="progress", mode="changed", left="b", right="中", field="x"),
                     dict(id="timeline", mode="ended", item="end", boundary="c", severity="error")],
                 guard=seed % 2 == 0)
    actions = [{"read": "v", "ids": None}, {"read": "early", "ids": ["a", "b"]}]
    for j in range(steps):
        if rng.random() < .1:
            actions.append({"undo": True})
            continue
        if rng.random() < .05:
            actions.append({"restore": given["elements"]})
            continue
        primary = rng.choice(ids)
        if rng.random() < .75:
            actions.append({"read": "v", "ids": rng.choice([[primary], [primary, rng.choice(ids)], None])})
        edit = {}
        for key in {primary: None, rng.choice(ids): None}:
            obj = {"x": rng.choice([None, 0, False, 1.125, "Δ", [True, j], {"v": -1}])}
            if key == "c":
                obj = {"at": rng.randrange(4)}
            elif key == "end":
                obj = {"start": 0, "end": rng.randrange(5)}
            edit[key] = None if rng.random() < .12 else obj
        actions.append(dict(write="v" if rng.random() < .92 else ["v", "early"],
                            who=rng.choice(["agent:a", "agent:b", "user:u", "user:v"]),
                            pending=[rng.choice(ids)] if rng.random() < .05 else [],
                            approval=rng.choice(["user:u", "agent:a"]) if rng.random() < .18 else None,
                            patch=edit))
    return dict(name=f"generated-{seed}", given=given, steps=actions)


def compare(cases):
    raw = subprocess.run(["node", str(ROOT / "portable/check.mjs"), "--stdin"], check=True,
                         input=wire(cases).encode("utf8"), stdout=subprocess.PIPE, timeout=120)
    actual = json.loads(raw.stdout)
    if len(cases) != len(actual):
        raise AssertionError("runner did not return every case")
    decisions = 0
    for case, observed in zip(cases, actual):
        expected = run_case(case)
        if expected["name"] != observed["name"] or len(expected["trace"]) != len(observed["trace"]):
            raise AssertionError(f"{case['name']}: trace mismatch")
        for j, (a, b) in enumerate(zip(expected["trace"], observed["trace"])):
            if wire(a) != wire(b):
                raise AssertionError(f"{case['name']} event {j} differs\nPY={wire(a)}\nJS={wire(b)}")
            decisions += 1
    return {"cases": len(cases), "transitions": decisions}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--seeds", type=int, default=10)
    p.add_argument("--steps", type=int, default=100)
    opts = p.parse_args()
    fixtures = json.loads((ROOT / "conformance/cases/transitions.json").read_bytes())
    cases = [generated(i, opts.steps) for i in range(opts.seeds)]
    print(wire(dict(vectors=compare(fixtures), generated=compare(cases))))
