"""Deterministic differential tests. Use --steps to stress the state machine."""
import argparse
from collections import Counter
from copy import deepcopy
import random
from statistics import median
from time import perf_counter

from .audit import wire
from .core import Document


def _require(condition, step, label, actual=None, expected=None):
    if not condition:
        raise AssertionError(f"{step}: {label}\nactual={actual!r}\nexpected={expected!r}")


def _fixture(guard, n):
    objects, rules, bindings = {}, [], {}
    for i in range(n):
        cue, asset, cut = f"cue{i}", f"asset{i}", f"cut{i}"
        objects[cue] = {"assetId": asset, "delay": 1, "x": i}
        objects[asset] = {"duration": i+2, "x": i}
        objects[cut] = {"at": i+4}
        bindings[f"computed{i}"] = {
            "start": ["get", cue, "delay", 0],
            "end": ["add", ["get", cue, "delay", 0], ["via", cue, "assetId", "duration"]]}
        rules.extend([
            dict(id=f"tail{i}", mode="ended", item=f"computed{i}", boundary=cut, severity="error"),
            dict(id=f"same{i}", mode="continuous", left=cue, right=asset, field="x", epsilon=.125),
            dict(id=f"move{i}", mode="changed", left=asset, right=f"asset{(i+1) % n}", field="x"),
            dict(id=f"direct{i}", mode="deadline", item=cue, boundary=cut),
        ])
    objects.update({"free": {"v": 0}, "key:base": {}, "consumer": {"sourceId": "base"}})
    return dict(elements=objects, rules=rules, observations=bindings, infer=True, guard=guard)


def _patch(rng, n, state):
    patch = {}
    for _ in range(rng.choice([1, 1, 1, 2, 3])):
        i, j = rng.randrange(n), rng.randrange(n)
        key, value = rng.choice([
            (f"asset{i}", {"duration": rng.randrange(15), "x": rng.randrange(4)}),
            (f"cut{i}", {"at": rng.randrange(12)}),
            (f"cue{i}", {"assetId": f"asset{j}", "delay": rng.randrange(8), "x": rng.randrange(5)}),
            (f"cue{i}", {"assetId": rng.choice(["unknown", "", 7, None]), "x": None}),
            (f"cue{i}", {"assetId": f"asset{j}", "end": rng.randrange(10)}),
            ("consumer", {"sourceId": rng.choice(["base", "asset0", "consumer", "free"])}),
            ("key:base", {"dependsOn": ["consumer"]}),
            ("base", {"v": rng.randrange(8)}),
            ("free", {"v": rng.randrange(20)}),
            (f"asset{i}", {"draw": "dynamic", "duration": 2}),
        ])
        if rng.random() < .3:
            value = dict(state.get(key, {}))
            field = rng.choice(["duration", "x", "at", "delay", "text", "end"])
            value[field] = rng.choice([None, "a", 0, False, 0.125, True, {"v": i}, [i, j], -1, 3])
        if rng.random() < .12:
            value = None
        patch[key] = value
    return patch


def differential(seed, steps=1000, *, guard=True, n=3):
    """Compare wire outputs step by step. Rejections are also observable transitions."""
    rng = random.Random(seed)
    opts = _fixture(guard, n)
    inc = Document(**opts, audit_mode="verify")
    full = Document(**opts, audit_mode="full")
    held = []
    counts = Counter()
    writes, eval_count, total = 0, 0, 0
    snapshots = [deepcopy(opts["elements"])]
    for step in range(steps):
        label = (seed, step, guard)
        before = inc.state()
        data = before["elements"]
        r = rng.random()
        if r < .09:
            a, b = inc.undo(), full.undo()
        elif r < .15:
            snap = rng.choice(snapshots)
            a, b = inc.restore(snap), full.restore(snap)
        elif r < .22 and before["owners"]:
            key = rng.choice(sorted(before["owners"]))
            owner = before["owners"][key]
            to = None if owner == "agent:x" or rng.random() < .7 else "agent:x"
            a, b = inc.handover(owner, key, to), full.handover(owner, key, to)
        else:
            patch = _patch(rng, n, data)
            ids = None if rng.random() < .12 else sorted(patch)
            x, y = inc.read(ids), full.read(ids)
            _require(x.scope == y.scope, label, "scope", x.scope, y.scope)
            if held and rng.random() < .22:
                x, y = rng.choice(held)
            elif rng.random() < .35:
                held.append((x, y))
                held = held[-10:]
            who = rng.choice(["agent:x", "agent:y", "user:u", "agent:x"])
            kwargs = {"pending": list(patch) if rng.random() < .02 else (),
                      "approval": "user:u" if rng.random() < .12 else None}
            p = inc.preview(who, x, patch, **kwargs)
            _require(wire(inc.state()) == wire(before), label, "preview mutated state")
            a = inc.write(who, x, patch, **kwargs)
            b = full.write(who, y, patch, **kwargs)
            writes += 1
            if p["audit"]:
                eval_count += p["audit"]["evaluated"]
                total += p["audit"]["total"]
            for k in ("ok", "code", "effects", "staleIds", "foreignIds"):
                _require(wire(a.get(k)) == wire(p.get(k)), label, "preview " + k, p, a)
        _require(wire(a) == wire(b), label, "event", a, b)
        now = inc.state()
        _require(wire(now) == wire(full.state()), label, "materialized state")
        if a is not None and not a["ok"]:
            _require(wire(now) == wire(before), label, "rejection mutated state")
        if rng.random() < .05:
            snapshots = (snapshots + [now["elements"]])[-6:]
        counts[a.get("code", a["kind"]) if a is not None else "emptyUndo"] += 1
    _require(wire(inc.events()) == wire(full.events()), seed, "history")
    return dict(seed=seed, steps=steps, guard=guard, writes=writes, assessedRules=eval_count,
                fullRuleCount=total, counts=dict(counts))


def benchmark(n=5000, runs=9):
    """Compare warmed read plus write with identical operations. Excludes construction."""
    elements = {f"s{i}": {"start": 0, "end": 10, "label": "x"} for i in range(n)}
    elements.update({f"c{i}": {"at": 10} for i in range(n)})
    rules = [dict(id=f"r{i}", mode="ended", item=f"s{i}", boundary=f"c{i}") for i in range(n)]
    results = {}
    histories = []
    for mode in ("incremental", "full"):
        doc = Document(elements, rules, infer=True, audit_mode=mode)
        ms = []
        sample = doc.preview("agent:a", doc.read(["c0"]), {"c0": {"at": 8}})
        for j in range(runs+1):
            t = perf_counter()
            event = doc.write("agent:a", doc.read(["c0"]), {"c0": {"at": 8 + (j % 2)}})
            ms.append(1000 * (perf_counter() - t))
            _require(event["ok"], j, "benchmark write")
        histories.append(wire([doc.state(), doc.events()]))
        results[mode] = dict(medianMs=round(median(ms[1:]), 4), evaluated=sample["audit"]["evaluated"])
    _require(histories[0] == histories[1], n, "benchmark divergence")
    return dict(rules=n, runs=runs, **results)


def main():
    p = argparse.ArgumentParser(description="Exercise SCAR differential checks")
    p.add_argument("--steps", type=int, default=500)
    p.add_argument("--seed", type=int, default=123)
    p.add_argument("--seeds", type=int, default=1)
    p.add_argument("--benchmark", type=int, metavar="RULES")
    p.add_argument("--runs", type=int, default=9)
    args = p.parse_args()
    if args.steps < 0 or args.seeds < 1 or args.runs < 1 or (args.benchmark is not None and args.benchmark < 1):
        p.error("invalid run size")
    if args.steps:
        for seed in range(args.seed, args.seed + args.seeds):
            for guard in (False, True):
                print(wire(differential(seed, args.steps, guard=guard)), flush=True)
    if args.benchmark:
        print(wire(benchmark(args.benchmark, args.runs)))


if __name__ == "__main__":
    main()
