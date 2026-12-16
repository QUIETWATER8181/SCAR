"""Verify a locally built bundle. No downloads, model calls or system-wide installs."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile


def check(condition, label):
    if not condition:
        raise AssertionError(label)


def check_links(project):
    for doc in project.rglob("*.md"):
        for link in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf8")):
            local = link.split("#")[0]
            if not local or "://" in local:
                continue
            path = (doc.parent / local).resolve()
            check(path.is_relative_to(project.resolve()) and path.exists(), f"broken link: {doc.name} {local}")


def run(out, run_suite=True):
    for line in (out / "SHA256SUMS.txt").read_text(encoding="utf8").splitlines():
        expected, name = line.split("  ", 1)
        check(Path(name).name == name, "invalid artifact name")
        check(sha256((out / name).read_bytes()).hexdigest() == expected, f"digest {name}")
    bundle, = out.glob("SCAR-*.zip")
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder) / "local review"
        work.mkdir()
        with ZipFile(bundle) as z:
            check(z.testzip() is None, "invalid zip")
            check(all((work / key).resolve().is_relative_to(work.resolve()) for key in z.namelist()),
                  "unexpected path")
            z.extractall(work)
        project = work / "SCAR"
        check_links(project)
        for name, rel in (("scar.pyz", "scar.pyz"), ("scar.mjs", "portable/scar.mjs"),
                          ("scar-lab.html", "demo/scar-lab.html")):
            check((out / name).read_bytes() == (project / rel).read_bytes(), "archive mismatch " + rel)

        def call(*args, cwd=work, stdin=None):
            return subprocess.run(args, cwd=cwd, input=stdin, stdout=subprocess.PIPE,
                                  timeout=180, check=True).stdout

        py = sys.executable
        cmd = [py, "-I", "-S", project / "scar.pyz"]
        example = project / "examples"
        version = call(*cmd, "--version").decode().strip()
        print(version, "isolated CLI", flush=True)
        file = example / "timeline.json"
        patch = example / "shorten.json"
        preview = json.loads(call(*cmd, "review", file, "--changes", patch, "--verify"))
        check(preview["rows"][0]["value"]["effects"] == 3, "preview effects")
        schema = json.loads(call(*cmd, "schema", example / "private-link.json"))
        check(schema["rows"][0]["id"] == "pullFrom", "field inventory")
        page = json.loads(call(*cmd, "read", example / "parts.csv", "--focus", "SKU007"))
        check(page["rows"][0]["id"] == "row:2", "focus")
        check(json.loads(call(*cmd, "agent", file, "--project", stdin=b'{"op":"describe"}\n'))["count"] == 1,
              "agent")
        db = work / "tmp.scar.db"
        call(*cmd, "index", db, "sync", "--add", "parts", example / "parts.csv", "--add", "card", example / "card.json")
        linked = json.loads(call(*cmd, "linked", db, example / "linked.json", "--add", "parts",
                                 example / "parts-next.csv", "--add", "card", example / "card.json"))
        check(linked["rows"][0]["value"]["eligible"] is False, "linked review")
        call(*cmd, "demo")
        call(*cmd, "project-demo")
        call(*cmd, "verify", "--steps", "30")

        wheels = list(project.glob("*.whl"))
        if wheels:
            wheel, = wheels
            site = work / "site"
            call(py, "-m", "pip", "install", "--no-index", "--no-deps", "--target", site, wheel)
            script = """
import sys
sys.path.insert(0, sys.argv[1])
from scar_local import Document, Journal, __version__
from scar_local.timeline import Timeline
import json
from pathlib import Path
p = Timeline(json.loads(Path(sys.argv[2]).read_bytes()),audit_mode="verify")
assert not p.review({"open":{"frames":100}})["ok"]
with Journal.create("probe.scar.db", {"v":{}}) as d:
    assert d.write("agent:x", d.read(), {"v":{"a":1}})["ok"]
with Journal("probe.scar.db") as d:
    assert d.revision == 1
print("SCAR " + __version__)
"""
            check(call(py, "-I", "-S", "-c", script, site, file).decode().strip() == version,
                  "isolated wheel version")
            print("wheel and journal OK", flush=True)

        if os.environ.get("SCAR_TEST_WINDOWS_OCR"):
            from PIL import Image, ImageDraw, ImageFont
            image = Image.new("RGB", (600, 130), "white")
            ImageDraw.Draw(image).text((20, 20), "状态收敛 SCAR 123", font=ImageFont.truetype("msyh.ttc", 55), fill="black")
            image.save(work / "test.png")
            region = json.loads(call(py, project / "scar.pyz", "region", "test.png", "--ocr", "windows"))
            check("状态收敛" in region["rows"][0]["value"]["text"], "archive OCR")
            print("archive OCR OK", flush=True)

        call(py, "tools/build_lab.py", "--check", cwd=project)
        if run_suite:
            call(py, "-m", "unittest", "discover", "-s", "tests", cwd=project)
            if shutil.which("node"):
                print(call("node", "portable/check.mjs", cwd=project).decode().strip(), flush=True)
                print(call(py, "tools/compare_runtimes.py", cwd=project).decode().strip(), flush=True)
        print("verified", bundle.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--quick", action="store_true", help="omit full test and cross-runtime suites")
    opts = parser.parse_args()
    run(opts.folder.resolve(), not opts.quick)
