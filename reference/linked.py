"""Stage cross-file revisions against explicit bindings, without changing native files."""
import argparse
from collections import defaultdict
from copy import deepcopy
import json
from pathlib import Path
import sys

from .audit import number, wire
from .context import View, digest, size
from .engine import AuditEngine
from .files import unique
from .index import Index, _hash, _name

_ABSENT = object()


def _schema(value, checks):
    if not checks:
        raise ValueError("invalid cross-file policy: " + value)


def _path(path):
    _schema("path", isinstance(path, list) and
            all(isinstance(x, str) or (type(x) is int and x >= 0) for x in path))
    return tuple(path)


def _value(obj, path):
    for part in path:
        if isinstance(obj, dict) and isinstance(part, str) and part in obj:
            obj = obj[part]
        elif isinstance(obj, list) and type(part) is int and 0 <= part < len(obj):
            obj = obj[part]
        else:
            return _ABSENT
    return obj


def _convert(value, kind):
    if kind == "exact":
        return value
    if kind == "trim":
        return value.strip() if isinstance(value, str) else _ABSENT
    if kind == "number":
        if isinstance(value, str):
            try:
                value = json.loads(value.strip())
            except ValueError:
                return _ABSENT
        return value if number(value) else _ABSENT
    raise ValueError("unknown conversion")


class Bindings:
    """Resolve exact IDs or unique row keys. Never guess among ambiguous candidates."""

    def __init__(self, policy):
        _schema("top level", isinstance(policy, dict) and {"bindings", "rules"} <= policy.keys()
                and policy.keys() <= {"bindings", "rules", "observations"})
        definitions = policy["bindings"]
        _schema("bindings", isinstance(definitions, dict) and definitions)
        _schema("rules", isinstance(policy["rules"], list) and policy["rules"])
        self.sources, self.ids, self.fields = set(), {}, {}
        self.matches = defaultdict(lambda: defaultdict(list))
        for name, binding in definitions.items():
            _schema("binding", isinstance(name, str) and name and isinstance(binding, dict) and
                    (set(binding) == {"id", "fields"} or set(binding) == {"match", "fields"}))
            if "id" in binding:
                locator = binding["id"]
                _schema("locator", isinstance(locator, str) and "#" in locator and locator.partition("#")[2])
                self.sources.add(_name(locator.partition("#")[0]))
                self.ids[name] = locator
            else:
                match = binding["match"]
                _schema("match", isinstance(match, dict) and set(match) == {"source", "prefix", "path", "equals"})
                source, prefix = _name(match["source"]), match["prefix"]
                _schema("prefix", isinstance(prefix, str))
                self.sources.add(source)
                group = (source, prefix, _path(match["path"]))
                self.matches[group][wire(match["equals"])].append(name)
            _schema("fields", isinstance(binding["fields"], dict) and binding["fields"])
            self.fields[name] = {}
            for field, entry in binding["fields"].items():
                _schema("field", isinstance(field, str) and field and isinstance(entry, dict)
                        and "path" in entry and entry.keys() <= {"path", "as"})
                kind = entry.get("as", "exact")
                _schema("conversion", kind in ("number", "trim", "exact"))
                self.fields[name][field] = (_path(entry["path"]), kind)

    def resolve(self, index):
        located = {}
        counts = defaultdict(int)
        exact = index._elements(ids=self.ids.values())
        for name, key in self.ids.items():
            if key in exact:
                located[name] = (key, exact[key])
                counts[name] = 1
        # One pass per distinct key definition, shared by all expected values.
        for (source, prefix, path), expected in self.matches.items():
            sql = "SELECT id,body FROM records WHERE source=? AND body IS NOT NULL ORDER BY pos"
            for key, body in index.db.execute(sql, (source,)):
                if not key.partition("#")[2].startswith(prefix):
                    continue
                row = json.loads(body)
                value = _value(row, path)
                if value is _ABSENT:
                    continue
                for name in expected.get(wire(value), ()):
                    counts[name] += 1
                    located[name] = (key, row)
        elements, issues, locations = {}, {}, {}
        for name, fields in self.fields.items():
            if counts[name] != 1:
                issues[name] = {"matches": counts[name]}
                continue
            locator, row = located[name]
            locations[name] = locator
            obj = {}
            for field, (path, kind) in fields.items():
                value = _convert(_value(row, path), kind)
                if value is _ABSENT:
                    issues.setdefault(name, {"missingFields": []})["missingFields"].append(field)
                else:
                    obj[field] = value
            elements[name] = obj
        return elements, locations, issues


def review_refresh(index, policy, files, *, selections=None, commit=None, verify=False):
    """Dry by default. A matching proposal receipt may commit only to the projection index."""
    policy = deepcopy(policy)
    bindings = Bindings(policy)
    if set(files) != bindings.sources:
        raise ValueError("supply exactly the source aliases used in the policy")
    if commit is not None and (not isinstance(commit, str) or len(commit) != 64):
        raise ValueError("expected the receipt of a clean preview")
    with index._transaction(write=True, preview=commit is None):
        rev, source = index._version()
        before, old_locations, old_issues = bindings.resolve(index)
        engine = AuditEngine(before, policy["rules"], policy.get("observations"),
                             "verify" if verify else "incremental")
        for rule_id, plan in engine.plan.items():
            for read in plan.direct:
                if read.element not in bindings.fields or read.field not in bindings.fields[read.element]:
                    raise ValueError(f"unknown input for rule {rule_id}: {read.element}.{read.field}")
        status = index._sync(files, selections=selections)
        after, locations, issues = bindings.resolve(index)
        changed = sorted(k for k in set(before) | set(after) if wire(before.get(k)) != wire(after.get(k)))
        transition = engine.assess(before, after, changed)
        candidate = engine.checks | transition.results
        blocked = sorted(key for key, item in candidate.items()
                         if item["code"] == "UNVERIFIED" or (item["severity"] == "error" and item["code"] != "OK"))
        safe = not blocked and not issues
        # Include evidence, since changing an OCR implementation can change projections.
        receipt = digest(wire(["linked/1", source, status["source"], policy, before, after,
                               old_locations, locations, old_issues, issues, candidate]))
        if commit is not None:
            if commit != receipt:
                raise ValueError("stale preview: inputs, policy or index changed")
            if not safe:
                raise ValueError("cannot accept unresolved bindings or blocking findings")
            catalog = index._catalog()
            if any(_hash(Path(path)) != catalog[name + "#@source"]["sha256"] for name, path in files.items()):
                raise ValueError("a file changed while preparing the commit")
        return dict(rev=rev, source=source, candidate=status["source"], candidateRev=status["rev"],
                    eligible=safe, committed=commit is not None, receipt=receipt,
                    blocked=blocked, issues=issues, previousIssues=old_issues,
                    before=old_locations, after=locations, changed=changed,
                    evaluated=len(transition.results), total=len(candidate), effects=transition.effects,
                    findings={k: c for k, c in candidate.items() if c["code"] != "OK"})


def review_page(result, budget=4096, cursor=None, measure=size):
    rows = {"0:summary": {k: result[k] for k in
                         ("eligible", "receipt", "evaluated", "total", "candidateRev", "committed")}}
    for name, issue in result["issues"].items():
        rows["1:unresolved:" + name] = issue
    for entry in result["effects"]:
        rows["2:transition:" + entry["rule"]] = entry
    for name, observation in result["findings"].items():
        rows["3:finding:" + name] = observation
    changed = set(result["changed"])
    for name, locator in result["after"].items():
        rows["4:binding:" + name] = dict(before=result["before"].get(name), after=locator,
                                          valueChanged=name in changed)
    return View(None, result["rev"], rows, ids=sorted(rows), fingerprint=result["source"],
                meta={"proposal": result["receipt"]}).page(budget, cursor, measure)


def main():
    p = argparse.ArgumentParser(description="Check proposed index inputs against a cross-file policy")
    p.add_argument("database", type=Path)
    p.add_argument("policy", type=Path)
    p.add_argument("--add", nargs=2, action="append", required=True, metavar=("ALIAS", "PATH"))
    p.add_argument("--region", nargs=2, action="append", default=[], metavar=("ALIAS", "JSON"))
    p.add_argument("--commit", metavar="RECEIPT", help="Commit only this clean preview to the index")
    p.add_argument("--budget", type=int, default=4096)
    p.add_argument("--cursor", type=json.loads)
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if not args.database.is_file():
        p.error("initialize the project with reference.index sync first")
    if len(dict(args.add)) != len(args.add) or len(dict(args.region)) != len(args.region):
        p.error("duplicate source alias")
    if args.commit is not None and args.cursor is not None:
        p.error("commit cannot be paginated")
    try:
        policy = json.loads(args.policy.read_bytes(), object_pairs_hook=unique)
        selections = {key: json.loads(value, object_pairs_hook=unique) for key, value in args.region}
        with Index(args.database) as index:
            result = review_refresh(index, policy, dict(args.add), selections=selections,
                                    commit=args.commit, verify=args.verify)
        if args.commit is not None:
            answer = dict(committed=True, rev=result["candidateRev"], source=result["candidate"])
        else:
            answer = review_page(result, args.budget, args.cursor)
        sys.stdout.buffer.write(wire(answer).encode("utf8"))
    except (ValueError, TypeError, OSError, KeyError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
