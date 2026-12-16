"""Host-held field selections over whole-element revisions.

The model sees only the selected fields. Full row pre-images stay in the host.
"""
from copy import copy, deepcopy
from .context import View


def addresses(spec):
    if not isinstance(spec, dict) or not spec:
        raise ValueError("expected named field paths")
    paths, branches = {}, {}
    terminal = object()
    for name, item in spec.items():
        if (not isinstance(name, str) or not name or not isinstance(item, dict) or
                set(item) != {"id", "path"} or not isinstance(item["id"], str) or not item["id"]):
            raise ValueError("each named field needs an element ID and path")
        key, path = item["id"], item["path"]
        if not isinstance(path, list) or not 0 < len(path) <= 64:
            raise ValueError("expected a path of 1 to 64 segments")
        node = branches.setdefault(key, {})
        for part in path:
            if not isinstance(part, str) and not (type(part) is int and part >= 0):
                raise ValueError("expected a string key or nonnegative array index")
            if terminal in node:
                raise ValueError("overlapping field selections")
            node = node.setdefault(part, {})
        if node:
            raise ValueError("overlapping field selections")
        node[terminal] = True
        paths[name] = (key, tuple(path))
    return paths


def _locate(record, path):
    current = record
    for i, field in enumerate(path):
        if isinstance(current, list) and type(field) is int and field < len(current):
            present = True
        elif isinstance(current, dict) and isinstance(field, str):
            present = field in current
        else:
            raise ValueError("path cannot be resolved")
        if i == len(path) - 1:
            return current, field, present
        if not present:
            raise ValueError("missing intermediate parent")
        current = current[field]
    raise ValueError("empty field path")


class Selection:
    """One immutable selection per host snapshot. The basis includes every selected ID."""

    def __init__(self, elements, paths, basis=None, *, fingerprint=None):
        self._paths = paths
        self._basis = basis
        self._rows = {}
        records = {}
        for name, (key, path) in paths.items():
            if key not in elements:
                raise ValueError("unknown element")
            self._rows[key] = elements[key]
            parent, field, present = _locate(elements[key], path)
            record = {"element": key, "path": list(path), "present": present}
            if present:
                record["value"] = parent[field]
            records[name] = record
        self._view = View(None, basis.rev if basis is not None else 0, records, ids=list(records),
                          fingerprint=fingerprint, meta={"op": "select", "partial": True})

    @property
    def rev(self):
        return self._view.rev

    @property
    def scope(self):
        return self._basis.scope if self._basis is not None else None

    def page(self, *args, **kwargs):
        return self._view.page(*args, **kwargs)

    def expand(self, changes):
        """Only construct a candidate. Acceptance is a separate host operation."""
        if not isinstance(changes, dict) or not changes or changes.keys() - self._paths.keys():
            raise ValueError("expected changes to named selections only")
        patch = {}
        for name, edit in changes.items():
            if not isinstance(edit, dict) or set(edit) not in ({"set"}, {"remove"}):
                raise ValueError("choose exactly one of set or remove")
            key, path = self._paths[name]
            if key not in patch:
                patch[key] = deepcopy(self._rows[key])
            # A Python caller may have shared one list across siblings. Editing one
            # JSON path must not edit the other by alias.
            node = patch[key]
            for segment in path[:-1]:
                node[segment] = copy(node[segment])
                node = node[segment]
            parent, leaf, present = _locate(patch[key], path)
            if "set" in edit:
                parent[leaf] = deepcopy(edit["set"])
            elif edit["remove"] is True and isinstance(parent, dict) and present:
                del parent[leaf]
            else:
                raise ValueError("only an existing object key can be removed")
        return patch
