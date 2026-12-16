"""Compiled incremental audit with a full-recompute reference path."""
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass

from .audit import audit, delta, wire
from .observations import Inputs, compile_observations


def _different(previous, candidate, field):
    # Row absence matters for get-with-default. Never equate false, 0, null or absence.
    if previous is None or candidate is None:
        return previous is not candidate
    if field not in previous or field not in candidate:
        return (field in previous) != (field in candidate)
    old, new = previous[field], candidate[field]
    if type(old) is type(new) and (old is None or type(old) in (bool, str, int)):
        return old != new
    return old != new or wire(old) != wire(new)


def _evaluate(elements, inputs):
    name = inputs.rule["id"]
    if not inputs.computed:
        return audit(elements, [inputs.rule])[name]
    sample, missing = inputs.sample(elements)
    if missing:
        return dict(code="UNVERIFIED", severity=inputs.rule.get("severity", "warning"),
                    inputs=inputs.rule_inputs, evidence={"unavailable": missing})
    return audit(sample, [inputs.rule])[name]


def full_audit(elements, rules, observations=None):
    """Independent selection oracle: recompute every rule, never consult indexed watches."""
    if not observations:
        return audit(elements, rules)
    rules = tuple(rules)
    compiled = compile_observations(observations)
    if compiled.keys() & elements.keys():
        raise ValueError("an observation cannot shadow a physical ID")
    audit({}, rules)
    return dict(sorted((r["id"], _evaluate(elements, Inputs(r, compiled))) for r in rules))


@dataclass
class Transition:
    results: dict
    watches: dict
    effects: list
    triggers: dict
    total: int

    def work(self):
        return {"total": self.total, "evaluated": len(self.results),
                "rules": sorted(self.results), "triggers": self.triggers}


class AuditEngine:
    """Watchers are always for the last committed state, never a rejected candidate."""

    def __init__(self, elements, rules, observations=None, mode="incremental"):
        if mode not in ("incremental", "full", "verify"):
            raise ValueError("invalid audit mode")
        self.mode = mode
        self.rules = tuple(deepcopy(list(rules)))
        self.observations = deepcopy({} if observations is None else observations)
        compiled = compile_observations(self.observations)
        self._check_keys(elements)
        self.checks = full_audit(elements, self.rules, self.observations)
        self.plan = {rule["id"]: Inputs(rule, compiled) for rule in self.rules}
        self.groups = [frozenset(x.element for x in p.direct) for p in self.plan.values()]
        self.links = frozenset(pointer.field for p in self.plan.values() for pointer, _ in p.links)
        self._fields = defaultdict(dict)
        self._watched = {}
        for key, inputs in self.plan.items():
            self._bind(key, inputs.watches(elements))

    def _check_keys(self, elements):
        if self.observations.keys() & elements.keys():
            raise ValueError("an observation cannot shadow a physical ID")

    def _bind(self, key, reads):
        previous = self._watched.get(key, frozenset())
        for read in previous - reads:
            row = self._fields[read.element]
            row[read.field].remove(key)
            if not row[read.field]:
                del row[read.field]
            if not row:
                del self._fields[read.element]
        for read in reads - previous:
            self._fields[read.element].setdefault(read.field, set()).add(key)
        self._watched[key] = reads

    def _affected(self, previous, candidate, changed):
        reasons = defaultdict(list)
        for key in sorted(changed):
            if key in self.observations:
                raise ValueError("cannot write to an observation")
            for field, rules in sorted(self._fields.get(key, {}).items()):
                if _different(previous.get(key), candidate.get(key), field):
                    for rule in rules:
                        reasons[rule].append([key, field])
        return {rule: reasons[rule] for rule in sorted(reasons)}

    def assess(self, previous, candidate, changed):
        """Stage a patch to cached results and field bindings without publishing either."""
        triggers = self._affected(previous, candidate, changed)
        if self.mode == "full":
            results = full_audit(candidate, self.rules, self.observations)
        else:
            direct = (self.plan[k].rule for k in triggers if not self.plan[k].computed)
            results = audit(candidate, direct)
            results.update((k, _evaluate(candidate, self.plan[k])) for k in triggers if self.plan[k].computed)
        watches = {k: self.plan[k].watches(candidate) for k in results if self.plan[k].links}
        effects = delta({key: self.checks[key] for key in results}, results)
        if self.mode == "verify":
            reference = full_audit(candidate, self.rules, self.observations)
            if (wire(self.checks | results) != wire(reference) or
                    wire(effects) != wire(delta(self.checks, reference))):
                raise AssertionError("incremental audit disagrees with full audit")
            for key, inputs in self.plan.items():
                if inputs.watches(candidate) != watches.get(key, self._watched[key]):
                    raise AssertionError(f"stale binding for rule {key}")
        return Transition(results, watches, effects, triggers, len(self.plan))

    def publish(self, transition):
        for key, reads in transition.watches.items():
            self._bind(key, reads)
        self.checks.update(transition.results)

    def explain(self, key):
        return dict(rule=deepcopy(self.plan[key].rule), result=deepcopy(self.checks[key]),
                    reads=[[r.element, r.field] for r in sorted(self._watched[key])])
