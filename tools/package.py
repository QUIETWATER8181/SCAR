"""Build an offline source bundle, a Python zip application and an optional wheel."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from reference import __version__


def files():
    names = [".gitattributes", ".gitignore", "README.md", "README.zh-CN.md",
             "LICENSE", "BENCHMARK.md", "CONTRIBUTING.md", "CHANGELOG.md",
             "pyproject.toml", "requirements-optional.txt"]
    for pattern in ("reference/*.py", "reference/windows-ocr.ps1", "spec/*.md",
                    "essay/why-scar.md", "conformance/*.md", "conformance/cases/*.json",
                    "tools/*.py", "tools/*.cjs", "tests/*.py", "demo/*.html",
                    "portable/*.mjs", "portable/*.md", "examples/*.md", "examples/*.json",
                    "examples/*.srt", "examples/*.csv"):
        names.extend(p.relative_to(ROOT).as_posix() for p in ROOT.glob(pattern) if p.is_file())
    for name in sorted(set(names)):
        path = ROOT / name
        if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
            raise ValueError(f"unexpected external path: {name}")
        yield name, path.read_bytes()


def add(z, name, data):
    info = ZipInfo(name, date_time=(2026, 12, 16, 0, 0, 0))
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    z.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)


def build(out, wheel=False):
    out.mkdir(parents=True, exist_ok=True)
    sources = dict(files())
    bundle = out / "scar.pyz"
    with ZipFile(bundle, "w") as z:
        add(z, "__main__.py", b"from scar_local.cli import main\nmain()\n")
        add(z, "LICENSE", sources["LICENSE"])
        for key, body in sources.items():
            if key.startswith("reference/"):
                add(z, "scar_local/" + key.split("/", 1)[1], body)
    products = [bundle]
    for key in ("demo/scar-lab.html", "portable/scar.mjs"):
        dest = out / Path(key).name
        dest.write_bytes(sources[key])
        products.append(dest)
    if wheel:
        # Operate on a disposable copy. No build directory or egg metadata in the source tree.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for key, data in sources.items():
                (root / key).parent.mkdir(parents=True, exist_ok=True)
                (root / key).write_bytes(data)
            env = {**os.environ, "SOURCE_DATE_EPOCH": "1797379200", "PIP_NO_INDEX": "1"}
            subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation",
                            "--no-index", "--wheel-dir", "wheels", "."], cwd=root, check=True, env=env)
            built, = (root / "wheels").glob("*.whl")
            dest = out / built.name
            shutil.copyfile(built, dest)
            products.append(dest)
    archive = out / f"SCAR-{__version__}.zip"
    with ZipFile(archive, "w") as z:
        for name, data in sources.items():
            add(z, "SCAR/" + name, data)
        for product in products:
            if product.suffix in (".whl", ".pyz"):
                add(z, "SCAR/" + product.name, product.read_bytes())
    products.append(archive)
    lines = [sha256(p.read_bytes()).hexdigest() + "  " + p.name for p in products]
    (out / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf8", newline="\n")
    return lines


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--wheel", action="store_true", help="also build wheel using installed setuptools and pip")
    args = p.parse_args()
    if args.out.resolve() == ROOT or args.out.resolve().is_relative_to(ROOT / "reference"):
        p.error("choose a dedicated output directory")
    for line in build(args.out.resolve(), args.wheel):
        print(line)
