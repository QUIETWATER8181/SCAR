"""Static read dependencies. Data only: never resolve URIs or execute expressions."""
from collections import ChainMap, defaultdict, deque
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Scope:
    ids: frozenset
    missing: frozenset
    reasons: tuple

    def describe(self):
        return {"ids": sorted(self.ids), "missing": sorted(self.missing),
                "globalRead": bool(self.reasons), "reasons": list(self.reasons)}


_SINGLE = {"parentId", "sourceId", "assetId", "maskId", "targetId", "$ref"}
_MANY = {"dependsOn", "inputIds", "childrenIds"}
_DYNAMIC = {"expression", "script", "draw", "query", "formula", "dynamic"}
_RANGE = re.compile(r"(?:(?:'((?:[^']|'')+)'|([^'!\[\]:]+))!)?"
                    r"\$?([A-Za-z]{1,3})\$?([1-9]\d{0,6})(?::\$?([A-Za-z]{1,3})\$?([1-9]\d{0,6}))?")
_FUNCTIONS = {"SUM", "MIN", "MAX", "AVERAGE", "COUNT", "COUNTA", "ABS", "ROUND", "IF", "AND", "OR"}


def _formula(expr, local, sheets):
    """Yield row keys only for static A1 references. Reject unsupported computations."""
    from openpyxl.formula import Tokenizer
    from openpyxl.formula.tokenizer import TokenizerError
    try:
        tokens = Tokenizer(expr).items
    except (TokenizerError, IndexError, ValueError) as exc:
        raise ValueError("unparsed formula") from exc
    if not tokens:
        raise ValueError("empty formula")
    remaining = 4096
    for token in tokens:
        if token.type == "FUNC" and token.subtype == "OPEN" and token.value[:-1].upper() not in _FUNCTIONS:
            raise ValueError("dynamic or unsupported function")
        if token.type == "OPERAND" and token.subtype == "ERROR":
            raise ValueError("formula error")
        if token.type != "OPERAND" or token.subtype != "RANGE":
            continue
        m = _RANGE.fullmatch(token.value)
        if not m:
            raise ValueError("external, named or unsupported range")
        quoted, plain, _, first, _, last = m.groups()
        title = (quoted or plain or "").replace("''", "'").casefold()
        number = sheets.get(title) if title else local
        if not number:
            raise ValueError("unresolved sheet")
        a, b = sorted((int(first), int(last or first)))
        remaining -= b - a + 1
        if remaining < 0 or b > 1048576:
            raise ValueError("range limit")
        for row in range(a, b + 1):
            yield f"sheet:{number}:{row}"


def _members(node):
    """Inspect every nested object key, including children of literal containers."""
    pending = [node]
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            yield from value.items()
            pending.extend(v for v in value.values() if isinstance(v, (dict, list)))
        elif isinstance(value, list):
            pending.extend(v for v in value if isinstance(v, (dict, list)))


def _links(node, singles):
    """The explicit links profile recognizes named fields even inside nested groups."""
    todo = [node]
    while todo:
        current = todo.pop()
        if isinstance(current, list):
            todo.extend(current)
        elif isinstance(current, dict):
            for key, value in current.items():
                if key in _DYNAMIC and value is not None:
                    yield key, None
                elif key in singles and value is not None:
                    yield key, value
                elif key in _MANY:
                    if isinstance(value, list):
                        for ref in value:
                            yield key, ref
                    else:
                        yield key, None
                elif isinstance(value, (dict, list)):
                    todo.append(value)


def _split(key, namespaced):
    if namespaced:
        alias, _, locator = key.partition("#")
        return alias + "#", locator
    return "", key


def _alias(local, obj):
    if local.startswith("item:") and isinstance(obj.get("value"), dict):
        value = obj["value"].get("id")
        if isinstance(value, str):
            return value
    if local.startswith("key:"):
        return local[4:]
    return None


def _sheet(local, obj):
    if re.fullmatch(r"sheet:\d+:\d+", local) and isinstance(obj.get("title"), str):
        return obj["title"].casefold()
    return None


def _closure(roots, keys, links, errors, downstream=False):
    pending = deque(roots)
    seen, reasons = set(), set()
    while pending:
        key = pending.popleft()
        if key in seen:
            continue
        seen.add(key)
        reasons.update(f"{key}: {error}" for error in errors.get(key, ()))
        pending.extend(links.get(key, ()))
    missing = seen - keys
    if missing:
        reasons.add("unresolved target")
    if downstream and errors:
        reasons.add("impact may omit dynamic dependencies")
    return Scope(frozenset(seen), frozenset(missing), tuple(sorted(reasons)))


class Graph:
    """Closed-world dependency graph. Staged replacements are visible only on commit."""

    def __init__(self, elements, *, namespaced=False, rules=(), link_fields=(), groups=(),
                 literal_fields=None):
        if isinstance(link_fields, str):
            raise ValueError("pass a list of reference field names")
        fields = frozenset(link_fields)
        if any(not isinstance(key, str) or not key for key in fields) or fields & (_MANY | _DYNAMIC):
            raise ValueError("invalid custom reference field")
        self.namespaced = namespaced
        self.singles = _SINGLE | fields
        if isinstance(literal_fields, str):
            raise ValueError("literal_fields must be a list of field names")
        self.literals = frozenset(literal_fields) if literal_fields is not None else None
        if self.literals is not None:
            overlap = self.literals & (self.singles | _MANY | _DYNAMIC)
            if overlap or not all(isinstance(k, str) and k for k in self.literals):
                raise ValueError("literal fields must be named, with no overlap with reference or dynamic fields")
        self.keys = frozenset(elements)
        self.edges, self.errors = {}, {}
        self.reverse = defaultdict(set)
        self.sheets = defaultdict(dict)
        self.aliases = defaultdict(lambda: defaultdict(set))
        for key, obj in elements.items():
            prefix, local = _split(key, namespaced)
            self.aliases[prefix][local].add(key)
            alias = _alias(local, obj)
            if alias is not None:
                self.aliases[prefix][alias].add(key)
            title = _sheet(local, obj)
            if title is not None:
                self.sheets[prefix][title] = local.split(":")[1]

        self.pairs = defaultdict(set)
        for rule in rules:
            a, b = ((rule["item"], rule["boundary"]) if rule["mode"] in ("ended", "deadline")
                    else (rule["left"], rule["right"]))
            self.pairs[a].add(b)
            self.pairs[b].add(a)
        for group in groups:
            # A star has the same transitive closure as a clique and needs linear space.
            if group:
                anchor = min(group)
                for key in group:
                    if key != anchor:
                        self.pairs[anchor].add(key)
                        self.pairs[key].add(anchor)
        for key in self.pairs.keys() - self.keys:
            self._install(key, self.pairs[key], set())
        for key, obj in elements.items():
            self._install(key, *self._extract(key, obj))

    def role(self, field):
        if field in self.singles:
            return "link"
        if field in _MANY:
            return "links"
        if field in _DYNAMIC:
            return "dynamic"
        if self.literals is not None and field in self.literals:
            return "literal"
        return "unknown"

    def _extract(self, key, obj):
        prefix, local = _split(key, self.namespaced)
        edges, errors = set(self.pairs.get(key, ())), set()
        if self.literals is not None:
            for field, _ in _members(obj):
                if self.role(field) == "unknown":
                    errors.add("unclassified field " + field)
        for field, target in _links(obj, self.singles):
            if not isinstance(target, str) or not target.strip() or "://" in target:
                errors.add("unsupported " + field)
                continue
            if self.namespaced and "#" in target:
                edges.add(target)
                continue
            options = self.aliases[prefix].get(target, ())
            if len(options) > 1:
                errors.add("ambiguous " + field)
            edges.update(options or {prefix + target})
        if re.fullmatch(r"sheet:\d+:\d+", local):
            cells = obj.get("cells", [])
            if not isinstance(cells, list):
                errors.add("unrecognized spreadsheet row")
                cells = []
            for cell in cells:
                if isinstance(cell, str) and cell.startswith("="):
                    try:
                        targets = _formula(cell, local.split(":")[1], self.sheets.get(prefix, {}))
                        edges.update(prefix + x for x in targets)
                    except (ImportError, ValueError) as exc:
                        errors.add(str(exc))
        return edges, errors

    def _install(self, key, edges, errors):
        old = self.edges.get(key, set())
        for target in old - edges:
            self.reverse[target].discard(key)
            if not self.reverse[target]:
                del self.reverse[target]
        for target in edges - old:
            self.reverse[target].add(key)
        for table, values in ((self.edges, edges), (self.errors, errors)):
            if values:
                table[key] = values
            else:
                table.pop(key, None)

    def stage(self, old, candidate, changed):
        """Return a sparse replacement, or None if references elsewhere can rebind."""
        edits = {}
        for key in changed:
            if key not in old or key not in candidate:
                return None
            local = _split(key, self.namespaced)[1]
            if (_alias(local, old[key]) != _alias(local, candidate[key]) or
                    _sheet(local, old[key]) != _sheet(local, candidate[key])):
                return None
            edges, errors = self._extract(key, candidate[key])
            if edges != self.edges.get(key, set()) or errors != self.errors.get(key, set()):
                edits[key] = (edges, errors)
        return StagedGraph(self, edits) if edits else self

    def closure(self, roots, *, downstream=False):
        return _closure(roots, self.keys, self.reverse if downstream else self.edges, self.errors, downstream)

    def publish(self):
        return self


class StagedGraph:
    def __init__(self, current, edits):
        self.current, self.edits = current, edits
        self.edges = ChainMap({k: e for k, (e, _) in edits.items()}, current.edges)
        self.errors = ChainMap({k: r for k, (_, r) in edits.items()}, current.errors)

    def closure(self, roots):
        return _closure(roots, self.current.keys, self.edges, self.errors)

    def publish(self):
        for key, (edges, errors) in self.edits.items():
            self.current._install(key, edges, errors)
        return self.current
