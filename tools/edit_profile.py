"""Profile one, ten percent or all cuts with the reference present in the checkout."""
from pathlib import Path
from statistics import median
import json
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reference.core import Document


def run(n):
    data = {"s" + str(i): {"start": 0, "end": 10, "label": "x"} for i in range(n)}
    data.update({"c" + str(i): {"at": 10} for i in range(n)})
    rules = [dict(id="r" + str(i), mode="ended", item="s" + str(i), boundary="c" + str(i)) for i in range(n)]
    for k in (1, n // 10, n):
        doc = Document(data, rules, infer=True)
        keys = ["c" + str(i) for i in range(k)]
        timings = []
        for j in range(8):
            changes = {key: {"at": 8 + (j % 2)} for key in keys}
            t = perf_counter()
            event = doc.write("agent:a", doc.read(keys), changes)
            timings.append((perf_counter() - t) * 1000)
            if not event["ok"] or len(event["effects"]) != k:
                raise AssertionError("unexpected verdict or effect count")
        print(json.dumps(dict(rules=n, changed=k, medianMs=round(median(timings[1:]), 3))))


if __name__ == "__main__":
    for size in (1000, 5000):
        run(size)
