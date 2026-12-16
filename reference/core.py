"""In-memory host with read-only previews. Identity and approvals are trusted inputs."""
from copy import deepcopy
from dataclasses import dataclass
from functools import wraps
from threading import RLock

from .audit import wire
from .context import View
from .dependencies import Graph
from .engine import AuditEngine, Transition
from .fields import Selection, addresses


def locked(method):
    @wraps(method)
    def call(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return call


def _public_copy(value):
    """Copy a JSON tree for a caller. Internal committed rows are never mutated in place."""
    if type(value) is dict:
        return {key: _public_copy(item) for key, item in value.items()}
    if type(value) is list:
        return [_public_copy(item) for item in value]
    if value is None or type(value) in (str, bool, int, float):
        return value
    return deepcopy(value)


def valid_actor(who):
    return isinstance(who, str) and who.startswith(("user:", "agent:")) and bool(who.split(":", 1)[1])


def validate(values, delete=False):
    if not isinstance(values, dict):
        raise ValueError("object required")
    for key, value in values.items():
        if not isinstance(key, str) or not key or not (isinstance(value, dict) or delete and value is None):
            raise ValueError("expected a non-empty ID and an object")
    wire(values).encode("utf8")
    # Python's encoder silently coerces some non-JSON shapes, including integer keys.
    todo = list(values.values())
    while todo:
        value = todo.pop()
        if isinstance(value, dict):
            if not all(isinstance(k, str) for k in value):
                raise ValueError("keys must be strings")
            todo.extend(value.values())
        elif isinstance(value, list):
            todo.extend(value)
        elif value is not None and type(value) not in (int, float, str, bool):
            raise ValueError("expected a JSON value")


@dataclass
class Decision:
    event: dict
    candidate: dict | None = None
    owners: dict | None = None
    audit: Transition | None = None
    graph: object = None
    rebuilt: bool = False


@dataclass(frozen=True)
class Preimage:
    """Shared unchanged rows, exact prior versions of touched rows and optional key order."""
    rows: dict
    order: tuple | None
    snapshot: dict | None = None

    @classmethod
    def capture(cls, previous, candidate, ids, *, restore=False):
        # Replacing values preserves dict order. Undoing new IDs simply removes them.
        # A deletion or arbitrary snapshot restore also needs the previous order.
        needs_order = not restore and any(k not in candidate for k in ids)
        return cls({k: previous.get(k) for k in ids}, tuple(previous) if needs_order else None,
                   previous if restore else None)

    def recover(self, current):
        if self.snapshot is not None:
            return self.snapshot
        previous = current.copy()
        for key, value in self.rows.items():
            if value is None:  # Null is deletion at the top level, never a stored row.
                previous.pop(key, None)
            else:
                previous[key] = value
        if self.order is not None:
            previous = {k: previous[k] for k in self.order}
        return previous


class Document:
    def __init__(self, elements, rules=(), owners=None, guard=False, *, infer=False, link_fields=(),
                 observations=None, audit_mode="incremental", literal_fields=None):
        validate(elements)
        self._lock, self._source = RLock(), object()
        self._elements = deepcopy(elements)
        self._owners = dict(owners or {})
        if not self._owners.keys() <= elements.keys() or not all(map(valid_actor, self._owners.values())):
            raise ValueError("bad initial owners")
        if type(guard) is not bool or type(infer) is not bool:
            raise ValueError("guard and infer must be booleans")
        self._guard = guard
        self._rev, self._changed = 0, {}
        self._events, self._undo = [], []
        self._engine = AuditEngine(self._elements, rules, observations, audit_mode)
        if isinstance(link_fields, str) or (link_fields and not infer):
            raise ValueError("custom reference fields require infer=True and a list of keys")
        self._link_fields = tuple(link_fields)
        if literal_fields is not None and (not infer or not isinstance(literal_fields, (list, tuple))):
            raise ValueError("literal_fields requires infer=True and a list of literal names")
        self._literal_fields = tuple(literal_fields) if literal_fields is not None else None
        self._graph = self._build_graph(self._elements) if infer else None

    def _build_graph(self, elements):
        return Graph(elements, groups=self._engine.groups, literal_fields=self._literal_fields,
                     link_fields=(*self._link_fields, *self._engine.links))

    def _proposed_graph(self, candidate, changed):
        if self._graph is None:
            return None, False
        staged = None
        if self._engine.mode != "full":
            staged = self._graph.stage(self._elements, candidate, changed)
        if staged is None:
            return self._build_graph(candidate), True
        if self._engine.mode == "verify":
            full = self._build_graph(candidate)
            for table in ("edges", "errors"):
                active = {k: v for k, v in getattr(staged, table).items() if v}
                if active != getattr(full, table):
                    raise AssertionError("incremental graph does not match full graph")
        return staged, False

    @property
    @locked
    def revision(self):
        return self._rev

    @locked
    def state(self):
        return _public_copy(dict(elements=self._elements, owners=self._owners, rev=self._rev,
                             lastChanged=self._changed, checks=self._engine.checks))

    @locked
    def events(self):
        return _public_copy(self._events)

    @locked
    def explain(self, rule_id):
        """Field dependencies and evidence for one rule at the current revision."""
        return dict(rev=self._rev, **self._engine.explain(rule_id))

    @locked
    def read(self, ids=None, *, query="", since=None):
        if ids is not None and (not isinstance(ids, (list, tuple)) or
                                not all(isinstance(k, str) and k for k in ids)):
            raise ValueError("IDs must be a list of non-empty strings")
        scope = self._graph.closure(ids) if self._graph and ids is not None else None
        return View(self._source, self._rev, self._elements, ids, query, since, self._changed,
                    dependencies=scope)

    @locked
    def select(self, fields):
        paths = addresses(fields)
        keys = sorted({k for k, _ in paths.values()})
        scope = self._graph.closure(keys) if self._graph else None
        # The basis is never sent to the model. Do not serialize whole large rows.
        basis = View(self._source, self._rev, {}, ids=keys, dependencies=scope)
        return Selection(self._elements, paths, basis)

    def _field_proposal(self, selection, changes, reads):
        if (not isinstance(selection, Selection) or selection._basis is None or
                selection._basis._source is not self._source):
            raise ValueError("missing or foreign field selection")
        return [selection._basis, *reads], selection.expand(changes)

    @locked
    def preview_fields(self, who, selection, changes, *, reads=(), approval=None, pending=()):
        basis, patch = self._field_proposal(selection, changes, reads)
        return self.preview(who, basis, patch, approval=approval, pending=pending)

    @locked
    def write_fields(self, who, selection, changes, *, reads=(), approval=None, pending=()):
        basis, patch = self._field_proposal(selection, changes, reads)
        return self.write(who, basis, patch, approval=approval, pending=pending)

    def _publish(self, decision):
        event = decision.event
        kind = event["kind"]
        accepted = event["ok"]
        entry = dict(seq=len(self._events) + 1, rev=self._rev + int(accepted), **event)
        # The patch and metadata were detached at admission. Keep one internal
        # version and isolate the caller before changing state.
        outgoing = _public_copy(entry)
        if accepted:
            if kind in ("write", "restore"):
                self._undo.append(Preimage.capture(self._elements, decision.candidate, event["ids"],
                                                   restore=kind == "restore"))
            elif kind == "undo":
                self._undo.pop()
            if decision.graph is not None:
                self._graph = decision.graph.publish()
            if decision.audit is not None:
                self._engine.publish(decision.audit)
            self._elements, self._owners = decision.candidate, decision.owners
            self._rev = entry["rev"]
            self._changed.update(dict.fromkeys(event["ids"], self._rev))
        self._events.append(entry)
        return outgoing

    @locked
    def preview(self, who, basis, patch, *, approval=None, pending=()):
        """No writes, events, ownership, undo entries, or approval reservations."""
        decision = self._decide(who, basis, patch, approval, pending)
        report = {key: val for key, val in decision.event.items() if key not in ("patch", "approval")}
        report.update(preview=True, rev=self._rev, projectionRev=self._rev + int(report["ok"]),
                      audit=decision.audit.work() if decision.audit is not None else None,
                      graphRebuilt=decision.rebuilt)
        return _public_copy(report)

    @locked
    def write(self, who, basis, patch, *, approval=None, pending=()):
        """Always recheck the current state. A preview is never an authorization."""
        return self._publish(self._decide(who, basis, patch, approval, pending))

    def _decide(self, who, basis, patch, approval, pending):
        if not valid_actor(who):
            raise ValueError("unknown writer")
        views = list(basis) if isinstance(basis, (list, tuple)) else [basis]
        if not views or any(not isinstance(v, View) or v._source is not self._source for v in views):
            raise ValueError("missing or foreign read basis")
        patch = deepcopy(patch)
        validate(patch, delete=True)
        if not patch or patch.keys() & self._engine.observations.keys():
            raise ValueError("patch must target physical elements")
        targets = set(patch)
        base = min(v.rev for v in views)
        global_read = any(v.scope is None for v in views)
        deps = targets.union(*(v.scope or () for v in views))
        candidate = self._elements.copy()
        for key, val in patch.items():
            if val is None:
                candidate.pop(key, None)
            else:
                candidate[key] = val
        changed = {k for k in targets if candidate.get(k) != self._elements.get(k)
                   or wire(candidate.get(k)) != wire(self._elements.get(k))}
        for key in targets - changed:
            if key in self._elements:
                candidate[key] = self._elements[key]
        reasons = set()
        candidate_graph, rebuilt = self._proposed_graph(candidate, changed)
        if self._graph is not None:
            for view in views:
                if view.dependencies:
                    reasons.update(view.dependencies.reasons)
                    deps.update(view.dependencies.ids)
            roots = frozenset(deps)
            graphs = [(self._graph, self._elements)]
            if candidate_graph is not self._graph:
                graphs.append((candidate_graph, candidate))
            for graph, present in graphs:
                expanded = graph.closure(k for k in roots if k in present)
                deps.update(expanded.ids)
                reasons.update(expanded.reasons)
            global_read = global_read or bool(reasons)
        trace = dict(who=who, baseRev=base, readIds=None if global_read else sorted(deps),
                     patch=patch, approval=deepcopy(approval))
        if reasons:
            trace["globalReasons"] = sorted(reasons)
        stale = sorted(k for k in deps if self._changed.get(k, 0) > base)
        foreign = sorted(k for k in targets if k in self._owners and self._owners[k] != who)

        def reject(code, assessment=None):
            event = dict(kind="yielded", ok=False, code=code, ids=sorted(targets),
                         staleIds=stale, foreignIds=foreign, **trace)
            if assessment is not None:
                event["effects"] = assessment.effects
            return Decision(event, audit=assessment, rebuilt=rebuilt)

        if base < 0 or any(v.rev > self._rev for v in views):
            return reject("INVALID_BASE")
        pending = set(pending)
        if pending and (global_read or deps.intersection(pending)):
            return reject("BUSY")
        if approval is not None and (not isinstance(approval, str) or not approval.startswith("user:")
                                     or not valid_actor(approval) or base != self._rev):
            return reject("INVALID_APPROVAL")
        if foreign and approval is None:
            return reject("FOREIGN_OWNER")
        if stale or (global_read and base != self._rev):
            return reject("STALE_REV")
        if not changed:
            return reject("NO_CHANGE")
        assessment = self._engine.assess(self._elements, candidate, changed)
        if self._guard and any(x["after"]["severity"] == "error" and
                               x["kind"] in ("introduced", "worsened", "lostCoverage")
                               for x in assessment.effects):
            return reject("BOUNDARY_REGRESSION", assessment)
        owners = self._owners.copy()
        if who.startswith("user:"):
            for key in changed:
                owners.setdefault(key, who)
        event = dict(kind="write", ids=sorted(changed), ok=True, effects=assessment.effects, **trace)
        return Decision(event, candidate, owners, assessment, candidate_graph, rebuilt)

    @locked
    def handover(self, who, key, to=None):
        if (not valid_actor(who) or who != self._owners.get(key)
                or (to is not None and not valid_actor(to)) or who == to):
            raise ValueError("invalid transfer")
        owners = self._owners.copy()
        if to is None:
            del owners[key]
        else:
            owners[key] = to
        event = dict(kind="handover", ids=[key], ok=True, effects=[], who=who, to=to)
        return self._publish(Decision(event, self._elements, owners))

    @locked
    def restore(self, elements):
        validate(elements)
        if elements.keys() & self._engine.observations.keys():
            raise ValueError("cannot restore over an observation")
        return self._replace("restore", deepcopy(elements))

    @locked
    def undo(self):
        if not self._undo:
            return None
        frame = self._undo[-1]
        return self._replace("undo", frame.recover(self._elements), changed=set(frame.rows))

    def _replace(self, kind, candidate, changed=None):
        if changed is None:
            changed = {k for k in candidate.keys() | self._elements.keys()
                       if wire(candidate.get(k)) != wire(self._elements.get(k))}
        assessment = self._engine.assess(self._elements, candidate, changed)
        graph, rebuilt = self._proposed_graph(candidate, changed)
        event = dict(kind=kind, ids=sorted(changed), ok=True, effects=assessment.effects,
                     who="system", patch={k: candidate.get(k) for k in sorted(changed)})
        return self._publish(Decision(event, candidate, self._owners, assessment, graph, rebuilt))
