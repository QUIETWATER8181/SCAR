"""Reproducible policy contrasts and local index timing. No network or model."""
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from .audit import wire
from .context import View, digest
from .core import Document
from .files import project
from .index import Index


def comparisons():
    """Keep independent answers. The last case intentionally violates the profile."""
    prototype = {
        "input": {"v": 1},
        "output": {"sourceId": "input", "v": 2},
        "note": {"v": 0},
        "title": {"start": 0, "end": 10},
        "cut": {"at": 10},
    }
    policy = [dict(id="title-end", mode="ended", item="title", boundary="cut", severity="error")]
    normal = {"output": {"sourceId": "input", "v": 4}}
    cases = [
        # name, intervening edits, proposal, true inputs (including targets), expected acceptance
        ("unchanged", [], normal, ["input", "output"], True),
        ("target", [{"output": {"v": 9}}], normal, ["input", "output"], False),
        ("unrelated", [{"note": {"v": 3}}], normal, ["input", "output"], True),
        ("upstream", [{"input": {"v": 3}}], normal, ["input", "output"], False),
        ("edit-then-revert", [{"input": {"v": 3}}, {"input": {"v": 1}}], normal, ["input", "output"], False),
        ("new-overrun", [], {"cut": {"at": 7}}, ["cut", "title"], False),
        ("paired-repair", [], {"cut": {"at": 7}, "title": {"start": 0, "end": 7}}, ["cut", "title"], True),
        ("ownership-only", [], normal, ["input", "output"], False),
        ("hidden-link", [{"input": {"v": 3}}], normal, ["input", "output"], False),
    ]
    for name, edits, patch, known, expected in cases:
        elements = prototype.copy()
        if name == "hidden-link":
            elements["output"] = {"privateField": "input", "v": 2}
            patch = {"output": {"privateField": "input", "v": 4}}
        owners = {"output": "user:editor"} if name == "ownership-only" else {}
        doc = Document(elements, rules=policy, guard=True, owners=owners, infer=True)
        basis = doc.read(list(patch))
        if owners:
            doc.handover("user:editor", "output")
        for edit in edits:
            assert_ok = doc.write("agent:other", doc.read(list(edit)), edit)
            if not assert_ok["ok"]:
                raise RuntimeError(assert_ok)
        current = doc.state()["elements"]

        def unchanged(ids):
            def fingerprint(state):
                return digest(wire({k: state.get(k) for k in ids}))
            return fingerprint(elements) == fingerprint(current)

        result = doc.write("agent:planner", basis, patch)
        mapped = result
        if name == "hidden-link":
            local = Document(elements, rules=policy, guard=True, infer=True, link_fields=["privateField"])
            original = local.read(list(patch))
            for edit in edits:
                if not local.write("agent:other", local.read(list(edit)), edit)["ok"]:
                    raise RuntimeError("unexpected setup conflict")
            mapped = local.write("agent:planner", original, patch)
        yield dict(name=name, expected=expected, target=unchanged(patch), mapped=mapped["ok"],
                   document=digest(wire(elements)) == digest(wire(current)), declared=unchanged(known),
                   inferred=result["ok"], reason=result.get("code", "accepted"))


def timed(fn, repeats=5):
    times = []
    for _ in range(repeats):
        t = perf_counter()
        result = fn()
        times.append((perf_counter() - t) * 1000)
    return round(median(times), 2), result


def timing(root, n=5000):
    table = root / "parts.csv"
    linked = root / "project.json"
    linked.write_bytes(wire({"item": {"$ref": "parts#row:2201"}}).encode())
    records = [f"part-{i:05d},quantity-{i}" for i in range(n)]
    table.write_bytes("\n".join(records).encode())
    files = {"parts": table, "project": linked}
    query = "part-02200"

    def scan():
        data = {}
        for alias, path in files.items():
            data.update({alias + "#" + k: v for k, v in project(path)[1].items()})
        return View(None, 0, data, query=query).page()

    with Index(root / "cache.sqlite") as index:
        cold, initial = timed(lambda: index.sync(files), 1)
        warm, reused = timed(lambda: index.sync(files))
        slow, plain = timed(scan)
        hit, fast = timed(lambda: index.view(query=query).page())
        if plain["rows"] != fast["rows"] or fast["count"] != 1:
            raise AssertionError("different search results")
        records[2200] = "part-02200,quantity-9999"
        table.write_bytes("\n".join(records).encode())
        refresh, changed = timed(lambda: index.sync(files), 1)
        if changed["recordsWritten"] != 1 or changed["parsed"] != ["parts"]:
            raise AssertionError("unexpected delta")
        if index.view(query="quantity-9999").page()["count"] != 1:
            raise AssertionError("stale index")
        return dict(engine=index.engine, rows=initial["recordsWritten"], coldMs=cold,
                    warmSyncMs=warm, plainSearchMs=slow, indexedSearchMs=hit,
                    warmWrites=reused["recordsWritten"], refreshMs=refresh, deltaWrites=changed["recordsWritten"])


if __name__ == "__main__":
    for row in comparisons():
        print(wire(row))
    with TemporaryDirectory() as temp:
        print(wire(timing(Path(temp))))
