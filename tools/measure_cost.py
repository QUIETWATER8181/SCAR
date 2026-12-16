"""Measure request + response tokens for equivalent edits, and pre-image table allocations."""
import gc
from pathlib import Path
import sys
import tempfile
import tracemalloc

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from reference.core import Document, Preimage
from reference.agent import Session
from reference.audit import wire


def trial(path, points, route, tokenizer):
    shape = {"label": {"x": 12, "text": "速度"}}
    if points:
        shape["points"] = [[i, (i * 13) % 127] for i in range(points)]
    data = {"elements": {"curve": shape}}
    path.write_bytes(wire(data).encode())
    s = Session(path, project=True, budget=32768, encoding="o200k_base")
    totals = {"requestTokens": 0, "responseTokens": 0}

    def exchange(**kwargs):
        answer = s.handle(kwargs)
        if answer["next"] is not None:
            raise AssertionError("measurement requires a complete reply")
        totals["requestTokens"] += len(tokenizer.encode_ordinary(wire(kwargs)))
        totals["responseTokens"] += len(tokenizer.encode_ordinary(wire(answer)))
        return answer

    source = exchange(op="describe")["source"]
    doc = Document(**data)
    if route == "whole":
        obj = exchange(op="read", expect=source, ids=["curve"])["rows"][0]["value"]
        obj["label"]["x"] = 40
        patch = {"curve": obj}
        decision = exchange(op="preview", expect=source, changes=patch)
        doc.write("agent:a", doc.read(["curve"]), patch)
    else:
        paths = {"x": {"id": "curve", "path": ["label", "x"]}}
        if exchange(op="select", expect=source, paths=paths)["rows"][0]["value"]["value"] != 12:
            raise AssertionError("wrong field")
        change = {"x": {"set": 40}}
        decision = exchange(op="preview-fields", expect=source, paths=paths, changes=change)
        doc.write_fields("agent:a", doc.select(paths), change)
    if not decision["rows"][0]["value"]["wouldAccept"]:
        raise AssertionError("proposal unexpectedly rejected")
    return dict(points=points, route=route, **totals, total=sum(totals.values())), doc.state()


def allocation(sparse, rows=10000, steps=200):
    # Both paths use structural sharing for row objects. The experiment isolates
    # retained pre-image memory, excluding the initial table, journal and runtime.
    data = {str(i): {"x": i} for i in range(rows)}
    stack = []
    gc.collect()
    tracemalloc.start()
    try:
        for i in range(steps):
            new = data.copy()
            new["0"] = {"x": -i-1}
            stack.append(Preimage.capture(data, new, ["0"]) if sparse else data)
            data = new
        current = tracemalloc.get_traced_memory()[0]
        for expected in reversed(range(steps)):
            prev = stack.pop()
            data = prev.recover(data) if sparse else prev
            if data["0"]["x"] != -expected:
                raise AssertionError("incorrect history")
        return current
    finally:
        tracemalloc.stop()


if __name__ == "__main__":
    import tiktoken
    enc = tiktoken.get_encoding("o200k_base")
    with tempfile.TemporaryDirectory() as root:
        for n in (0, 32, 2048):
            full, a = trial(Path(root) / "input.json", n, "whole", enc)
            selected, b = trial(Path(root) / "input.json", n, "fields", enc)
            if wire(a) != wire(b):
                raise AssertionError("field submission changed the result")
            print(wire(full))
            print(wire(selected))
    print(wire({"allocatedBytes": {"wholeTables": allocation(False), "sparse": allocation(True)}}))
