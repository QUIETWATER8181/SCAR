"""Rebuild the offline lab using actual, independently re-audited timeline previews."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from reference.timeline import Timeline
from reference.engine import full_audit


def dataset():
    project = json.loads((ROOT / "examples/timeline.json").read_bytes())
    t = Timeline(project, audit_mode="verify")
    baseline = t.doc.state()["checks"]
    if not all(c["code"] == "OK" for c in baseline.values()):
        raise ValueError("demo baseline must be clean")
    result = {}
    for frames in range(72, 141):
        requested = {"open": {"frames": frames}}
        preview = t.review(requested)
        variants = [requested]
        if "alternative" in preview:
            variants.append(preview["alternative"]["changes"])
        states = []
        for changes in variants:
            proposal = t.review(changes, suggest=False)
            rows = t.rows | t.patch(changes)
            checks = full_audit(rows, t.rules, t.observations)
            failed = [k for k, check in checks.items() if check["code"] != "OK"]
            if failed != [e["rule"] for e in proposal.get("effects", [])]:
                raise ValueError("full and incremental results differ")
            if len(states) and (failed or not proposal["ok"]):
                raise ValueError("unverified adjustment")
            work = proposal["audit"]
            states.append(dict(
                patch=changes, failed=failed, evaluated=work["evaluated"] if work else 0,
                caption=[rows["title"]["start"], checks["end/title"]["evidence"]["end"]],
                sound=[rows["ring"]["start"], checks["end/ring"]["evidence"]["end"]],
                ambience=[rows["ambience"]["start"], checks["end/ambience"]["evidence"]["end"]],
                angle=(rows["rotorA"]["phase"] + frames * rows["rotorA"]["speed"]) % 360,
                next=rows["rotorB"]["phase"],
                arc=checks["phase/rotorB"]["evidence"]["left"],
            ))
        result[str(frames)] = states
    return {"fps": project["fps"], "rules": len(baseline), "states": result}


def html():
    template = (ROOT / "demo/template.html").read_text(encoding="utf8")
    payload = json.dumps(dataset(), ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    if template.count("{{verified}}") != 1:
        raise ValueError("missing data slot")
    return template.replace("{{verified}}", payload)


if __name__ == "__main__":
    out = ROOT / "demo/scar-lab.html"
    if "--check" in sys.argv:
        if out.read_text(encoding="utf8") != html():
            raise SystemExit("Rebuild with python tools/build_lab.py")
    else:
        out.write_text(html(), encoding="utf8", newline="\n")
    print(out)
