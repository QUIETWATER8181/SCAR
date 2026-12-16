"""Inventory fields and possible undeclared references without returning raw values."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

from .audit import wire
from .context import View
from .core import Document
from .dependencies import _members
from .files import unique


def _shape(value):
    if value is None:
        return "null"
    if type(value) is bool:
        return "boolean"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return "number"


def inventory(elements, graph):
    """Names are reported, values remain local. Coincidence does not grant authority."""
    counts = defaultdict(Counter)
    hits, references = Counter(), defaultdict(set)
    for key, element in elements.items():
        for field, value in _members(element):
            counts[field][_shape(value)] += 1
            values = value if isinstance(value, list) else (value,)
            matches = {x for x in values if isinstance(x, str) and x in elements and x != key}
            if matches:
                hits[field] += 1
                references[field].update(matches)
    rows = {}
    for field, shapes in counts.items():
        role = graph.role(field)
        row = dict(role=role, occurrences=sum(shapes.values()), shapes=dict(shapes),
                   matchesOtherId=hits[field], distinctTargets=len(references[field]))
        if role == "unknown" and hits[field]:
            row["review"] = "possible reference" if set(shapes) <= {"string", "null"} else "mixed or list reference"
        rows[field] = row
    # Put likely missing links near the start, then other unclassified fields.
    return dict(sorted(rows.items(), key=lambda p: ("review" not in p[1], p[1]["role"] != "unknown", p[0])))


def inventory_view(elements, graph, source):
    data = inventory(elements, graph)
    return View(None, 0, data, ids=list(data), ordered=True, fingerprint=source,
                meta={"op": "schema", "strict": graph.literals is not None,
                      "unknown": sum(r["role"] == "unknown" for r in data.values())})


def main():
    p = argparse.ArgumentParser(description="Inspect field roles in a logical SCR-2 document")
    p.add_argument("document", type=Path)
    p.add_argument("--budget", type=int, default=4096)
    p.add_argument("--cursor", type=json.loads)
    args = p.parse_args()
    try:
        raw = args.document.read_bytes()
        spec = json.loads(raw, object_pairs_hook=unique)
        if not isinstance(spec, dict) or spec.pop("profile", "document") != "document":
            raise ValueError("expected a logical document")
        spec["infer"] = True
        doc = Document(**spec)
        page = inventory_view(doc._elements, doc._graph, sha256(raw).hexdigest()).page(args.budget, args.cursor)
        sys.stdout.buffer.write(wire(page).encode("utf8"))
    except (TypeError, KeyError, ValueError, OSError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
