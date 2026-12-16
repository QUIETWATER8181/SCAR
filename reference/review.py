"""Bounded local review for plain documents, ordered timelines and real SubRip files."""
import argparse
import json
from hashlib import sha256
from pathlib import Path
import sys

from .audit import wire
from .captions import review_captions
from .context import View, digest, size
from .core import Document
from .files import unique
from .timeline import Timeline


def _json(raw):
    data = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    wire(data).encode("utf8")
    return data


def review_project(spec, changes=None, *, audit_mode="incremental", suggest=True):
    if not isinstance(spec, dict):
        raise ValueError("project must be an object")
    profile = spec.get("profile", "document")
    if profile == "timeline":
        project = Timeline(spec, audit_mode=audit_mode)
        doc = project.doc
        result = project.review(changes, suggest=suggest) if changes is not None else {}
        result["coverage"] = dict(unit="frames", fps=project.fps, rules=len(project.rules))
    elif profile == "document":
        allowed = {"elements", "rules", "owners", "infer", "guard", "link_fields", "literal_fields", "observations"}
        if "elements" not in spec or spec.keys() - allowed - {"profile"}:
            raise ValueError("expected document fields and elements")
        options = {k: spec[k] for k in allowed if k in spec}
        doc = Document(**options, audit_mode=audit_mode)
        result = doc.preview("agent:review", doc.read(), changes) if changes is not None else {}
        result["coverage"] = dict(rules=len(options.get("rules", [])))
    else:
        raise ValueError("unknown review profile")
    result["baseline"] = {k: v for k, v in doc.state()["checks"].items() if v["code"] != "OK"}
    return result


def records(report, profile):
    baseline = report["baseline"]
    effects, audit = report.get("effects", []), report.get("audit")
    summary = dict(profile=profile, baselineFindings=len(baseline), effects=len(effects),
                   alternative="alternative" in report, coverage=report["coverage"])
    if "ok" in report:
        summary["wouldAccept"] = report["ok"]
        if not report["ok"]:
            summary["reason"] = report["code"]
            if report.get("foreignIds"):
                summary["foreignIds"] = report["foreignIds"]
    if audit is not None:
        summary["evaluated"] = audit["evaluated"]
        summary["total"] = audit["total"]
    rows = {"0:summary": summary}
    for e in effects:
        name = e["rule"]
        row = dict(change=e["kind"], previous=e["before"], proposed=e["after"],
                   triggers=audit["triggers"].get(name, []))
        if name in report.get("context", {}):
            row["context"] = report["context"][name]
        rows["1:effect:" + name] = row
    if "alternative" in report:
        rows["2:alternative"] = report["alternative"]
    for key, value in baseline.items():
        rows["3:baseline:" + key] = value
    return rows


def review_view(path, changes=None, cuts=None, *, verify=False, suggest=True):
    path = Path(path)
    raw = path.read_bytes()
    change_data = Path(changes).read_bytes() if changes is not None else None
    patch = _json(change_data) if change_data is not None else None
    config_data = Path(cuts).read_bytes() if cuts is not None else None
    opts = dict(audit_mode="verify" if verify else "incremental", suggest=suggest)
    if path.suffix.lower() == ".srt":
        if config_data is None:
            raise ValueError("SubRip review requires --cuts")
        profile = "subrip"
        report = review_captions(raw, _json(config_data), patch, **opts)
    else:
        if config_data is not None:
            raise ValueError("--cuts applies only to SubRip")
        spec = _json(raw)
        profile = spec.get("profile", "document")
        report = review_project(spec, patch, **opts)
    stamps = [sha256(data).hexdigest() if data is not None else None for data in (raw, change_data, config_data)]
    fingerprint = digest(wire(["review/1", profile, stamps, opts]))
    rows = records(report, profile)
    return View(None, 0, rows, ids=list(rows), fingerprint=fingerprint)


def main():
    p = argparse.ArgumentParser(description="Preview local changes without editing the project")
    p.add_argument("path", type=Path)
    p.add_argument("--changes", type=Path, help="JSON of proposed changes")
    p.add_argument("--cuts", type=Path, help="Author-declared cuts and exceptions for .srt")
    p.add_argument("--verify", action="store_true", help="Check incremental output against full evaluation")
    p.add_argument("--no-suggest", action="store_true", help="Skip alternative proposals")
    p.add_argument("--budget", type=int, default=4096)
    p.add_argument("--encoding")
    p.add_argument("--cursor", type=json.loads)
    args = p.parse_args()
    try:
        measure = size
        if args.encoding:
            import tiktoken
            enc = tiktoken.get_encoding(args.encoding)
            measure = lambda text: len(enc.encode_ordinary(text))
        view = review_view(args.path, args.changes, args.cuts, verify=args.verify, suggest=not args.no_suggest)
        sys.stdout.buffer.write(wire(view.page(args.budget, args.cursor, measure)).encode("utf8"))
    except (ValueError, TypeError, KeyError, OSError, ImportError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
