"""Deterministic boundary checks and paired evidence for a proposed transition."""
import json
from math import isfinite


def wire(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def number(x):
    return type(x) is int or (type(x) is float and isfinite(x))


def same(x, y, eps):
    if number(x) and number(y):
        try:
            return abs(x - y) <= eps
        except OverflowError:
            return False
    if type(x) is not type(y):
        return False
    if isinstance(x, dict):
        return x.keys() == y.keys() and all(same(v, y[k], eps) for k, v in x.items())
    if isinstance(x, list):
        return len(x) == len(y) and all(same(a, b, eps) for a, b in zip(x, y))
    return x == y


def audit(elements, rules):
    """One rule per subject. No implicit grouping, wildcards or silent skips."""
    out = {}
    for rule in rules:
        if not isinstance(rule, dict) or not {"id", "mode"} <= rule.keys():
            raise ValueError("rule must have an ID and mode")
        name, mode = rule["id"], rule["mode"]
        severity = rule.get("severity", "warning")
        eps = rule.get("epsilon", 0)
        if not isinstance(name, str) or not name or name in out:
            raise ValueError("rule IDs must be unique and non-empty")
        if severity not in ("warning", "error") or not number(eps) or eps < 0:
            raise ValueError("severity or epsilon")
        interval = mode in ("ended", "deadline")
        if mode not in ("ended", "continuous", "changed", "deadline"):
            raise ValueError("unknown mode")
        keys = ("item", "boundary") if interval else ("left", "right")
        if set(rule) - set(keys) - {"id", "mode", "severity", "field", "epsilon"}:
            raise ValueError("unknown rule option")
        if not all(isinstance(rule.get(k), str) and rule[k] for k in keys):
            raise ValueError("bad target")
        a, b = (elements.get(rule[k]) for k in keys)
        if interval:
            if "field" in rule or "epsilon" in rule:
                raise ValueError("time comparisons are exact")
            start, end, at = (a or {}).get("start"), (a or {}).get("end"), (b or {}).get("at")
            deadline = mode == "deadline"
            evidence = dict(end=end, at=at) if deadline else dict(start=start, end=end, at=at)
            if not all(number(x) for x in evidence.values()) or (not deadline and start > end):
                code = "UNVERIFIED"
            else:
                if deadline:
                    code = "DEADLINE_MISS" if end > at else "OK"
                else:
                    code = "OVER_CARRY" if start < at < end else "OK"
                if code != "OK":
                    try:
                        over = end - at
                    except OverflowError:
                        over = None
                    if number(over):
                        evidence["overBy"] = over
                    else:
                        code = "UNVERIFIED"
        else:
            field = rule.get("field")
            if not isinstance(field, str) or not field:
                raise ValueError("field must be a non-empty key")
            sides = {k: obj[field] for k, obj in (("left", a), ("right", b))
                     if obj is not None and field in obj}
            evidence = sides
            if len(sides) < 2:
                code = "UNDER_CARRY" if mode == "continuous" and sides else "UNVERIFIED"
            elif same(sides["left"], sides["right"], eps):
                code = "OK" if mode == "continuous" else "STAGNATION"
            else:
                code = "UNDER_CARRY" if mode == "continuous" else "OK"
        out[name] = {"code": code, "severity": severity, "evidence": evidence,
                     "inputs": [rule[k] for k in keys]}
    return dict(sorted(out.items()))


def delta(before, after):
    """Compare two audits under the same immutable policy. Lost coverage isn't a fix."""
    if before.keys() != after.keys():
        raise ValueError("policy changed")
    changes = []
    for key in sorted(before):
        old, new = before[key], after[key]
        a, b = old["code"], new["code"]
        if a == b and (a == "OK" or (old == new and wire(old) == wire(new))):
            continue
        if b == "UNVERIFIED":
            kind = "lostCoverage" if a != b else "unverified"
        elif b == "OK":
            kind = "verified" if a == "UNVERIFIED" else "resolved"
        elif a in ("OK", "UNVERIFIED"):
            kind = "introduced"
        elif (b == a and b in ("OVER_CARRY", "DEADLINE_MISS") and
              new["evidence"]["overBy"] > old["evidence"]["overBy"]):
            kind = "worsened"
        else:
            kind = "updated"
        changes.append(dict(rule=key, kind=kind, before=old, after=new))
    return changes
