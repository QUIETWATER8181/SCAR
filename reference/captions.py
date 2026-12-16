"""Read-only review of real SubRip timings against explicit author-defined cuts."""
from bisect import bisect_right
from collections import defaultdict
import re

from .core import Document
from .engine import full_audit

_TIME = re.compile(r"(\d{1,6}):([0-5]\d):([0-5]\d)[,.](\d{3})", re.ASCII)
_MAX_CROSSINGS = 100_000


def _time(value):
    m = _TIME.fullmatch(value.strip())
    if not m:
        raise ValueError(f"invalid caption timestamp: {value!r}")
    h, minute, s, ms = map(int, m.groups())
    return ((h * 60 + minute) * 60 + s) * 1000 + ms


def parse_srt(data):
    """Decode UTF-8 SubRip. Reject ambiguous cues instead of dropping them."""
    text = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        raise ValueError("empty subtitle file")
    cues = {}
    for block in re.split(r"\n[ \t]*\n(?:[ \t]*\n)*", text):
        lines = block.split("\n")
        number = lines[0].strip()
        if not re.fullmatch("[0-9]+", number) or len(lines) < 3 or lines[1].count("-->") != 1:
            raise ValueError("expected numbered SubRip cue, timestamps and text")
        key = f"cue:{int(number)}"
        if key in cues:
            raise ValueError(f"duplicate caption ID: {key}")
        start, end = map(_time, lines[1].split("-->"))
        if start >= end:
            raise ValueError(f"invalid interval: {key}")
        if any("-->" in line for line in lines[2:]):
            raise ValueError(f"ambiguous cue separator: {key}")
        cues[key] = dict(start=start, end=end, text="\n".join(lines[2:]))
    return cues


def _valid_cuts(cuts):
    if not isinstance(cuts, dict) or not cuts:
        raise ValueError("cuts must map nonempty IDs to integer milliseconds")
    for key, at in cuts.items():
        if (not isinstance(key, str) or not key or type(at) is not int or at < 0):
            raise ValueError("bad cut ID or time")


def crossings(cues, cuts, *, limit=_MAX_CROSSINGS):
    """Enumerate all strictly internal cuts by a binary search per cue."""
    ordered = sorted((at, key) for key, at in cuts.items())
    times = [at for at, _ in ordered]
    found = set()
    for key, cue in cues.items():
        i = bisect_right(times, cue["start"])
        while i < len(times) and times[i] < cue["end"]:
            if len(found) >= limit:
                raise ValueError("too many crossings for one review, select a smaller excerpt")
            found.add((key, ordered[i][1]))
            i += 1
    return found


def _allow_list(allow, cues, cuts):
    if not isinstance(allow, list):
        raise ValueError("allow must be an array")
    pairs = set()
    for item in allow:
        if (not isinstance(item, list) or len(item) != 2 or
                not all(isinstance(x, str) for x in item) or item[0] not in cues or item[1] not in cuts):
            raise ValueError("allow expects [cue:N, cut-name] pairs")
        pairs.add(tuple(item))
    return pairs


def _edited(cues, cuts, changes):
    after_cues, after_cuts, patch = cues.copy(), cuts.copy(), {}
    for key, fields in changes.items():
        if not isinstance(fields, dict) or not fields:
            raise ValueError("timing changes require named fields")
        if key in cues and fields.keys() <= {"start", "end"}:
            obj = cues[key] | fields
            if not all(type(v) is int for v in fields.values()) or not 0 <= obj["start"] < obj["end"]:
                raise ValueError("invalid caption edit")
            after_cues[key] = patch[key] = obj
        elif key.startswith("cut:") and key[4:] in cuts and fields.keys() == {"at"}:
            after_cuts[key[4:]] = fields["at"]
            patch[key] = fields
        else:
            raise ValueError(f"unknown caption or cut edit: {key}")
    _valid_cuts(after_cuts)
    return after_cues, after_cuts, patch


def review_captions(data, config, changes=None, *, audit_mode="incremental", suggest=True):
    if not isinstance(config, dict) or config.keys() - {"cuts", "allow"}:
        raise ValueError("expected cuts and optional allow")
    if changes is not None and (not isinstance(changes, dict) or not changes):
        raise ValueError("empty or invalid timing changes")
    cues, cuts = parse_srt(data), config.get("cuts")
    _valid_cuts(cuts)
    allowed = _allow_list(config.get("allow", []), cues, cuts)
    after_cues, after_cuts, patch = _edited(cues, cuts, changes or {})
    old, new = crossings(cues, cuts), crossings(after_cues, after_cuts)
    pairs = sorted((old | new) - allowed)
    # The union matters: compiling only old failures misses new crossings.
    rules = [dict(id=f"{c}/{b}", mode="ended", item=c, boundary="cut:" + b, severity="error")
             for c, b in pairs]
    elements = {**cues, **{"cut:" + k: {"at": t} for k, t in cuts.items()}}
    doc = Document(elements, rules, guard=True, audit_mode=audit_mode)
    basis = doc.read()
    baseline = {k: v for k, v in doc.state()["checks"].items() if v["code"] != "OK"}
    result = doc.preview("agent:review", basis, patch) if patch else {}
    result["baseline"] = baseline
    result["coverage"] = dict(cues=len(cues), cuts=len(cuts), unit="ms", checkedPairs=len(pairs),
                              suppressedBefore=len(old & allowed), suppressedAfter=len(new & allowed),
                              violationsBefore=len(old - allowed), violationsAfter=len(new - allowed))
    if suggest and new - allowed:
        # Trimming an end can only remove crossings. Never propose changing explicit end edits.
        limits = defaultdict(list)
        for cue, cut in new - allowed:
            limits[cue].append(after_cuts[cut])
        alternative = dict(changes or {})
        for key, times in limits.items():
            if "end" in alternative.get(key, {}):
                return result
            alternative[key] = {**alternative.get(key, {}), "end": min(times)}
        fixed, fixed_cuts, revised = _edited(cues, cuts, alternative)
        if not crossings(fixed, fixed_cuts) - allowed and doc.preview("agent:review", basis, revised)["ok"]:
            checks = full_audit(elements | revised, rules)
            if all(c["code"] == "OK" for c in checks.values()):
                result["alternative"] = {"changes": alternative, "checkedRules": len(checks)}
    return result
