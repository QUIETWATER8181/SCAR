"""Compile a fixed, ordered shot list into explicit frame and motion observations."""
from copy import deepcopy

from .audit import number, wire
from .core import Document
from .engine import full_audit
from .observations import phase_at, play_frames


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _id(value):
    _require(isinstance(value, str) and value and not value.startswith("@"), "bad or reserved ID")
    return value


def _fields(row, required, optional=()):
    _require(isinstance(row, dict), "expected an object")
    _require(set(required) <= row.keys(), f"missing {sorted(set(required) - row.keys())}")
    unexpected = row.keys() - set(required) - set(optional)
    _require(not unexpected, f"unknown fields {sorted(unexpected)}")


def _whole(row, field, minimum=0):
    value = row.get(field, 0)
    _require(type(value) is int and minimum <= value <= 10**9, f"invalid frame count for {field}")


def _sum_frames(ids):
    parts = [["get", key, "frames"] for key in ids]
    while len(parts) > 1:
        parts = [["add", *parts[i:i+32]] if len(parts[i:i+32]) > 1 else parts[i]
                 for i in range(0, len(parts), 32)]
    return parts[0]


def _group_changes(elements, patch):
    return {key: {k: v for k, v in row.items()
                  if k not in elements[key] or wire(v) != wire(elements[key][k])}
            for key, row in patch.items() if wire(row) != wire(elements[key])}


class Timeline:
    """One baseline per review. Structural changes require a new compilation."""

    def __init__(self, spec, *, audit_mode="incremental"):
        _fields(spec, ("shots",), ("profile", "cues", "assets", "motions", "owners", "fps"))
        _require(spec.get("profile", "timeline") == "timeline", "unknown timeline profile")
        self.fps = spec.get("fps", 30)
        _require(number(self.fps) and 0 < self.fps <= 1000, "bad frame rate")
        self.rows, self.groups = {}, {}
        self.rules, self.observations, self.context = [], {}, {}
        self.slices, self.pairs = {}, []
        for group in ("shots", "assets", "cues", "motions"):
            rows = spec.get(group, [])
            _require(isinstance(rows, list), f"expected an array for {group}")
            for row in rows:
                _require(isinstance(row, dict), "bad timeline entry")
                key = _id(row.get("id"))
                _require(key not in self.rows, f"duplicate ID {key}")
                self.rows[key] = deepcopy(row)
                self.groups[key] = group
        self.shots = [k for k in self.rows if self.groups[k] == "shots"]
        _require(bool(self.shots), "timeline needs at least one shot")
        self.positions = {key: pos for pos, key in enumerate(self.shots)}
        self._validate(self.rows)
        self._compile()
        self.doc = Document(self.rows, self.rules, spec.get("owners"), guard=True, infer=True,
                            observations=self.observations, audit_mode=audit_mode)
        self._baseline = self.doc.read()

    def _validate(self, rows):
        tracks = set()
        for key, row in rows.items():
            group = self.groups[key]
            if group == "shots":
                _fields(row, ("id", "frames"), ("layout", "changeLayout"))
                _whole(row, "frames", 1)
                _require(type(row.get("changeLayout", False)) is bool, "changeLayout must be boolean")
                if row.get("changeLayout"):
                    pos = self.positions[key]
                    _require(pos and "layout" in row and "layout" in rows[self.shots[pos - 1]],
                             "layout change needs consecutive layouts")
            elif group == "assets":
                _fields(row, ("id", "frames"))
                _whole(row, "frames", 1)
            elif group == "motions":
                _fields(row, ("id", "shotId", "subject", "phase", "speed"), ("reset",))
                _require(_id(row["shotId"]) in self.positions, "unknown motion shot")
                _require(all(number(row[x]) and abs(row[x]) <= 10**9 for x in ("phase", "speed")),
                         "invalid angle or angular speed")
                _require(type(row.get("reset", False)) is bool, "reset must be boolean")
                pair = (row["shotId"], _id(row["subject"]))
                _require(pair not in tracks, "duplicate motion subject in a shot")
                tracks.add(pair)
            else:
                common = ("id", "shotId", "kind", "start")
                if row.get("kind") == "caption":
                    _fields(row, (*common, "duration"), ("through",))
                    _whole(row, "duration", 1)
                elif row.get("kind") == "sound":
                    _fields(row, (*common, "assetId"), ("through", "rate", "tail"))
                    _require(self.groups.get(_id(row["assetId"])) == "assets", f"unknown asset for {key}")
                    rate = row.get("rate", 1)
                    _require(number(rate) and .01 <= rate <= 100, "invalid playback rate")
                    _whole(row, "tail")
                else:
                    raise ValueError("unsupported cue")
                _whole(row, "start")
                start = self.positions.get(_id(row["shotId"]))
                end = self.positions.get(_id(row.get("through", row["shotId"])))
                _require(start is not None and end is not None and start <= end, "bad cue span")

    def _compile(self):
        tracks = {}
        for key, row in self.rows.items():
            group = self.groups[key]
            if group == "shots" and row.get("changeLayout"):
                left = self.shots[self.positions[key] - 1]
                self._rule("layout/" + key, "changed", {"from": left, "to": key},
                           left=left, right=key, field="layout")
            if group == "motions":
                tracks[(self.positions[row["shotId"]], row["subject"])] = key
            if group != "cues":
                continue
            first = self.positions[row["shotId"]]
            last = self.positions[row.get("through", row["shotId"])]
            allowed = self.shots[first:last+1]
            self.slices[key] = allowed
            duration = (["get", key, "duration"] if row["kind"] == "caption" else
                        ["add", ["playFrames", ["via", key, "assetId", "frames"], ["get", key, "rate", 1]],
                         ["get", key, "tail", 0]])
            item, edge = "@cue/" + key, "@limit/" + key
            self.observations[item] = {"end": ["add", ["get", key, "start"], duration]}
            self.observations[edge] = {"at": _sum_frames(allowed)}
            self._rule("end/" + key, "deadline", {"cue": key, "kind": row["kind"], "through": allowed[-1]},
                       item=item, boundary=edge)
        for (pos, subject), current in sorted(tracks.items()):
            previous = tracks.get((pos - 1, subject))
            if previous is None or self.rows[current].get("reset"):
                continue
            shot = self.shots[pos-1]
            self.pairs.append((previous, current, shot))
            # One time step separates the last displayed frame and the first of the next shot.
            end = ["phaseAt", ["get", previous, "phase"], ["get", previous, "speed"],
                   ["get", shot, "frames"]]
            difference = ["sub", end, ["wrap", ["get", current, "phase"], 360]]
            arc = ["sub", ["wrap", ["add", difference, 180], 360], 180]
            sample = "@arc/" + current
            self.observations[sample] = {"degrees": arc}
            self.observations["@zero"] = {"degrees": 0}
            self._rule("phase/" + current, "continuous",
                       {"subject": subject, "from": previous, "to": current, "unit": "degrees"},
                       left=sample, right="@zero", field="degrees", epsilon=1e-6)

    def _rule(self, key, mode, context, **kwargs):
        self.rules.append(dict(id=key, mode=mode, severity="error", **kwargs))
        self.context[key] = context

    def patch(self, changes):
        """Merge allowed UI field edits into whole-object replacements at this baseline."""
        _require(isinstance(changes, dict) and changes, "expected nonempty changes")
        patch = {}
        for key, change in changes.items():
            _require(key in self.rows and isinstance(change, dict), "unknown item or invalid edit")
            _require(not (change.keys() & {"id", "kind", "shotId", "through", "subject", "reset", "changeLayout"}),
                     "a structural change requires recompilation")
            patch[key] = {**self.rows[key], **deepcopy(change)}
        self._validate(self.rows | patch)
        return patch

    def _repair(self, candidate, effects, changed_fields):
        """Preserve explicit edits. Offer only an alternative revalidated on the whole timeline."""
        rows = deepcopy(candidate)
        bad = {e["rule"] for e in effects if e["kind"] in ("introduced", "worsened", "lostCoverage")}
        for key, allowed in self.slices.items():
            if "end/" + key not in bad:
                continue
            row = rows[key]
            limit = sum(rows[s]["frames"] for s in allowed)
            if row["kind"] == "caption":
                if "duration" in changed_fields.get(key, {}) or limit <= row["start"]:
                    return None
                row["duration"] = limit - row["start"]
            else:
                if "start" in changed_fields.get(key, {}):
                    return None
                length = play_frames(rows[row["assetId"]]["frames"], row.get("rate", 1)) + row.get("tail", 0)
                row["start"] = limit - length
                if row["start"] < 0:
                    return None
        # Propagate an adjusted start phase only through an originally continuous chain.
        adjusted = set()
        for prev, key, shot in self.pairs:
            if "phase/" + key not in bad and prev not in adjusted:
                continue
            if "phase" in changed_fields.get(key, {}):
                continue
            if self.doc.explain("phase/" + key)["result"]["code"] != "OK":
                continue
            rows[key]["phase"] = phase_at(rows[prev]["phase"], rows[prev]["speed"], rows[shot]["frames"])
            adjusted.add(key)
        return _group_changes(self.rows, rows)

    def review(self, changes, *, who="agent:review", suggest=True):
        _require(self.doc.revision == 0, "recompile after a committed baseline change")
        patch = self.patch(changes)
        # A review of an entire file uses a global basis, never a scoped write permit.
        basis = self._baseline
        result = self.doc.preview(who, basis, patch)
        result["context"] = {e["rule"]: self.context[e["rule"]] for e in result.get("effects", [])}
        if not suggest or result.get("code") != "BOUNDARY_REGRESSION":
            return result
        alternative = self._repair(self.rows | patch, result["effects"], changes)
        if alternative:
            revised = self.patch(alternative)
            check = self.doc.preview(who, basis, revised)
            if check["ok"]:
                complete = full_audit(self.rows | revised, self.rules, self.observations)
                if all(c["code"] == "OK" for c in complete.values()):
                    result["alternative"] = {"changes": alternative, "checkedRules": len(complete)}
        return result
