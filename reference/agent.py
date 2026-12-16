"""Read-only JSON Lines tool for a host-pinned file or SCR-2 project snapshot."""
import argparse
from collections import deque
from hashlib import sha256
import json
from pathlib import Path
import sys

from .audit import wire
from .context import View, digest, size
from .core import Document
from .files import project_bytes, unique
from .fields import Selection, addresses
from .review import records
from .schema import inventory_view
from .timeline import Timeline


def _list(value, name):
    if not isinstance(value, list) or not value or not all(isinstance(k, str) and k for k in value):
        raise ValueError("expected a nonempty list of " + name)
    return list(dict.fromkeys(value))


def _measure(encoding):
    if not encoding:
        return size
    import tiktoken
    tokenizer = tiktoken.get_encoding(encoding)
    return lambda data: len(tokenizer.encode_ordinary(data))


class Session:
    """The client can select data, never filesystem paths, identities or write privileges."""

    def __init__(self, path, *, project=False, budget=4096, encoding=None):
        self.path = Path(path).resolve(strict=True)
        self.project = project
        self.budget = budget
        self.measure = _measure(encoding)
        if type(budget) is not int or budget < 128:
            raise ValueError("session budget must be at least 128")
        self._load(self.path.read_bytes())

    def _load(self, raw):
        timeline = doc = None
        profile = "file"
        if self.project:
            spec = json.loads(raw, object_pairs_hook=unique)
            if not isinstance(spec, dict):
                raise ValueError("project must be an object")
            profile = spec.get("profile", "document")
            if profile == "timeline":
                timeline = Timeline(spec)
                doc = timeline.doc
            elif profile == "document":
                config = {k: v for k, v in spec.items() if k != "profile"}
                doc = Document(**config)
            else:
                raise ValueError("unsupported project profile")
            snapshot = doc.state()
            items, checks = snapshot["elements"], snapshot["checks"]
        else:
            items = project_bytes(self.path.suffix.lower(), raw)
            checks = {}
        self.items, self.checks, self.doc = items, checks, doc
        self.timeline, self.profile = timeline, profile
        self.basis = doc.read() if doc and not timeline else None
        self.source = sha256(raw).hexdigest()
        self.ops = {"describe": (), "map": (), "search": ("query",), "read": ("ids", "fields")}
        self.ops["select"] = ("paths",)
        if doc and not timeline:
            self.ops["preview-fields"] = ("paths", "changes")
        if doc:
            self.ops.update(audit=(), explain=("id",), preview=("changes", "suggest"))
            if doc._graph:
                self.ops["context"] = self.ops["impact"] = ("ids",)
                self.ops["schema"] = ()

    def _context(self, roots, downstream):
        graph = self.doc._graph
        scope = graph.closure(roots, downstream=downstream)
        links = graph.reverse if downstream else graph.edges
        # The first parent records one shortest path. Return roots before their neighbours.
        queue = deque((key, None) for key in roots)
        data = {}
        while queue:
            key, parent = queue.popleft()
            if key in data:
                continue
            record = {"from": parent, "present": key in self.items}
            if not downstream:
                record["object"] = self.items.get(key)
            if graph.errors.get(key):
                record["uncertain"] = sorted(graph.errors[key])
            data[key] = record
            queue.extend((other, key) for other in sorted(links.get(key, ())) if other not in data)
        return data, {"direction": "impact" if downstream else "inputs", "globalRead": bool(scope.reasons),
                      "missing": len(scope.missing), "uncertainties": len(scope.reasons)}

    def _preview(self, changes, suggest):
        if not isinstance(changes, dict) or not changes or type(suggest) is not bool:
            raise ValueError("invalid preview")
        if self.timeline:
            report = self.timeline.review(changes, suggest=suggest)
            coverage = dict(fps=self.timeline.fps, unit="frames", rules=len(self.checks))
        else:
            report = self.doc.preview("agent:review", self.basis, changes)
            coverage = dict(rules=len(self.checks))
        report["baseline"] = {key: row for key, row in self.checks.items() if row["code"] != "OK"}
        report["coverage"] = coverage
        return records(report, self.profile)

    def _view(self, req):
        op = req["op"]
        meta = {"op": op}
        if op == "describe":
            data = {"session": {"profile": self.profile, "elements": len(self.items),
                                "rules": len(self.checks), "operations": sorted(self.ops),
                                "readOnly": True}}
        elif op in ("map", "search"):
            query = req.get("query") if op == "search" else ""
            if not isinstance(query, str) or (op == "search" and not query.strip()):
                raise ValueError("search requires query text")
            return View(None, 0, self.items, query=query, fingerprint=self.source, meta=meta)
        elif op == "select":
            return Selection(self.items, addresses(req.get("paths")), fingerprint=self.source)
        elif op == "preview-fields":
            selection = self.doc.select(req.get("paths"))
            patch = selection.expand(req.get("changes"))
            data = self._preview(patch, False)
            meta["proposal"] = digest(wire([req["paths"], req["changes"]]))
        elif op == "read":
            keys = _list(req.get("ids"), "IDs")
            data = {key: self.items.get(key) for key in keys}
            if "fields" in req:
                fields = _list(req["fields"], "field names")
                data = {key: None if obj is None else {f: obj[f] for f in fields if f in obj}
                        for key, obj in data.items()}
                meta.update(partial=True, selection=digest(wire(fields)))
        elif op == "schema":
            return inventory_view(self.items, self.doc._graph, self.source)
        elif op in ("context", "impact"):
            data, info = self._context(_list(req.get("ids"), "IDs"), op == "impact")
            meta.update(info)
        elif op == "audit":
            data = {key: row for key, row in self.checks.items() if row["code"] != "OK"}
            meta["total"] = len(self.checks)
        elif op == "explain":
            name = req.get("id")
            if not isinstance(name, str) or name not in self.checks:
                raise ValueError("unknown rule")
            data = {name: self.doc.explain(name)}
        else:
            data = self._preview(req.get("changes"), req.get("suggest", True))
            meta["proposal"] = digest(wire([req["changes"], req.get("suggest", True)]))
        return View(None, 0, data, ids=list(data), fingerprint=self.source, ordered=True, meta=meta)

    def handle(self, req):
        if not isinstance(req, dict):
            raise ValueError("request must be an object")
        op = req.get("op")
        if not isinstance(op, str) or op not in self.ops:
            raise ValueError("unknown or disabled operation")
        if req.keys() - {"op", "expect", "budget", "cursor"} - set(self.ops[op]):
            raise ValueError("unknown argument")
        if op not in ("describe", "map", "search") and "expect" not in req:
            raise ValueError("pass the source hash as expect")
        requested = req.get("budget", self.budget)
        if type(requested) is not int or not 128 <= requested <= self.budget:
            raise ValueError("budget outside session limits")
        # One immutable snapshot per response. No paths are accepted in the request.
        raw = self.path.read_bytes()
        current = sha256(raw).hexdigest()
        if req.get("expect", current) != current:
            raise ValueError("source changed, refresh the snapshot")
        if current != self.source:
            self._load(raw)
        return self._view(req).page(requested, req.get("cursor"), self.measure)


def serve(session, incoming, outgoing):
    """One response per UTF-8 line. Bad input cannot switch sources or mutate the host."""
    for line in incoming:
        try:
            req = json.loads(line, object_pairs_hook=unique)
            wire(req).encode("utf8")
            answer = session.handle(req)
        except (ValueError, KeyError, TypeError, ArithmeticError, RecursionError, OSError) as exc:
            # Do not echo data or local paths in error responses.
            message = "request rejected"
            if isinstance(exc, ValueError) and str(exc) in (
                "source changed, refresh the snapshot", "pass the source hash as expect",
                "unknown or disabled operation", "unknown argument", "budget outside session limits",
                "budget too small for a framed fragment", "stale or invalid cursor", "unknown rule"
            ):
                message = str(exc)
            answer = {"error": message}
        outgoing.write(wire(answer).encode("utf-8") + b"\n")
        outgoing.flush()


def main():
    parser = argparse.ArgumentParser(description="Serve a fixed local file over read-only JSON Lines")
    parser.add_argument("file", type=Path)
    parser.add_argument("--project", action="store_true", help="Treat input as timeline or document JSON")
    parser.add_argument("--budget", type=int, default=4096)
    parser.add_argument("--encoding")
    args = parser.parse_args()
    session = Session(args.file, project=args.project, budget=args.budget, encoding=args.encoding)
    serve(session, sys.stdin.buffer, sys.stdout.buffer)


if __name__ == "__main__":
    main()
