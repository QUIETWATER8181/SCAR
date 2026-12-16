"""Small, data-only observation language. No eval, file lookup or model calls."""
from dataclasses import dataclass
from fractions import Fraction
import math

from .audit import number, wire


class Unavailable(ValueError):
    """Data was missing or did not support an observation."""


@dataclass(frozen=True, order=True)
class Read:
    element: str
    field: str

    def fetch(self, elements, default=...):
        row = elements.get(self.element)
        if row is not None:
            if self.field in row:
                return row[self.field]
            if default is not ...:
                return default
        raise Unavailable(f"missing {self.element}.{self.field}")


def _target(elements, pointer):
    key = pointer.fetch(elements)
    if not isinstance(key, str) or not key:
        raise Unavailable(f"invalid reference {pointer.element}.{pointer.field}")
    return key


def play_frames(frames, rate):
    """Count occupied sample frames using the decimal rate, without a binary overrun."""
    if type(frames) is not int or frames < 0 or not number(rate) or rate <= 0:
        raise Unavailable("invalid playback duration")
    return math.ceil(Fraction(frames) / Fraction(str(rate)))


def phase_at(phase, speed, frames):
    if type(frames) is not int or frames < 0:
        raise Unavailable("invalid sample position")
    result = (Fraction(str(phase)) + Fraction(str(speed)) * frames) % 360
    return int(result) if result.denominator == 1 else float(result)


# Arity bounds and pure evaluators. All arithmetic is on finite JSON numbers.
_OPERATORS = {
    "playFrames": (2, 2, lambda xs: play_frames(*xs)),
    "phaseAt": (3, 3, lambda xs: phase_at(*xs)),
    "add": (2, 32, sum),
    "sub": (2, 2, lambda xs: xs[0] - xs[1]),
    "mul": (2, 32, math.prod),
    "div": (2, 2, lambda xs: xs[0] / xs[1]),
    "min": (2, 32, min),
    "max": (2, 32, max),
    "abs": (1, 1, lambda xs: abs(xs[0])),
}


def _id(value):
    if not isinstance(value, str) or not value:
        raise ValueError("expected a non-empty element or field name")
    return value


@dataclass(frozen=True)
class Expr:
    op: str
    args: tuple
    reads: frozenset
    links: frozenset

    def observe(self, elements):
        if self.op == "get":
            return self.args[0].fetch(elements, self.args[1])
        if self.op == "via":
            pointer, field = self.args
            return Read(_target(elements, pointer), field).fetch(elements)
        if self.op == "literal":
            return self.args[0]
        values = [arg.observe(elements) for arg in self.args]
        if not all(number(v) for v in values):
            raise Unavailable("non-numeric input to " + self.op)
        try:
            if self.op == "wrap":
                if values[1] <= 0:
                    raise Unavailable("period must be positive")
                result = values[0] % values[1]
            else:
                result = _OPERATORS[self.op][2](values)
        except ArithmeticError as exc:
            raise Unavailable("undefined " + self.op) from exc
        if not number(result):
            raise Unavailable("non-finite result of " + self.op)
        return result


def compile_expr(source, depth=0):
    """A field expression reads only physical rows. Limit recursive input depth."""
    if depth > 24:
        raise ValueError("observation expression exceeds depth limit")
    if number(source):
        return Expr("literal", (source,), frozenset(), frozenset())
    if not isinstance(source, list) or not source or not isinstance(source[0], str):
        raise ValueError("expected a number or an observation expression")
    op, *args = source
    if op == "get" and len(args) in (2, 3):
        read = Read(_id(args[0]), _id(args[1]))
        default = args[2] if len(args) == 3 else ...
        if default is not ...:
            wire(default)
        return Expr(op, (read, default), frozenset([read]), frozenset())
    if op == "via" and len(args) == 3:
        read = Read(_id(args[0]), _id(args[1]))
        field = _id(args[2])
        return Expr(op, (read, field), frozenset([read]), frozenset([(read, field)]))
    if op == "literal" and len(args) == 1:
        wire(args[0])
        return Expr(op, tuple(args), frozenset(), frozenset())
    low, high = (2, 2) if op == "wrap" else _OPERATORS.get(op, (1, 0, None))[:2]
    if not low <= len(args) <= high:
        raise ValueError(f"unknown observation or wrong arity: {op}")
    parts = tuple(compile_expr(a, depth + 1) for a in args)
    return Expr(op, parts, frozenset().union(*(a.reads for a in parts)),
                frozenset().union(*(a.links for a in parts)))


def rule_fields(rule):
    if rule["mode"] == "deadline":
        return (Read(rule["item"], "end"), Read(rule["boundary"], "at"))
    if rule["mode"] == "ended":
        return (Read(rule["item"], "start"), Read(rule["item"], "end"), Read(rule["boundary"], "at"))
    return tuple(Read(rule[side], rule["field"]) for side in ("left", "right"))


def compile_observations(observations):
    if not isinstance(observations, dict):
        raise ValueError("observations must be a mapping")
    result = {}
    for name, fields in observations.items():
        if not isinstance(fields, dict) or not fields:
            raise ValueError("observation fields must be a non-empty mapping")
        result[_id(name)] = {_id(field): compile_expr(expr) for field, expr in fields.items()}
    for fields in result.values():
        for expr in fields.values():
            if any(read.element in result for read in expr.reads):
                raise ValueError("observations may reference only physical elements")
    return result


class Inputs:
    """All inputs to a single rule, including inactive branches of a failed read."""

    def __init__(self, rule, observations):
        self.rule = rule
        self.computed = {}
        self.direct = set()
        self.links = set()
        for read in rule_fields(rule):
            if read.element not in observations:
                self.direct.add(read)
                continue
            if read.field not in observations[read.element]:
                raise ValueError(f"undefined observation {read.element}.{read.field}")
            expr = observations[read.element][read.field]
            self.computed[read] = expr
            self.direct.update(expr.reads)
            self.links.update(expr.links)

    def watches(self, elements):
        active = set(self.direct)
        for pointer, field in self.links:
            try:
                active.add(Read(_target(elements, pointer), field))
            except Unavailable:
                pass  # The pointer itself remains watched, even when absent.
        return frozenset(active)

    def sample(self, elements):
        rows = {key: elements[key] for key in self.rule_inputs if key in elements}
        errors = {}
        for dest, expr in self.computed.items():
            try:
                rows.setdefault(dest.element, {})[dest.field] = expr.observe(elements)
            except Unavailable as exc:
                errors[f"{dest.element}.{dest.field}"] = str(exc)
        return rows, errors

    @property
    def rule_inputs(self):
        a, b = ("item", "boundary") if self.rule["mode"] in ("ended", "deadline") else ("left", "right")
        return [self.rule[a], self.rule[b]]
