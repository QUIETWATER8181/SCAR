"""Read one selected spatial or temporal region. Local OCR is opt-in."""
import argparse
import base64
import csv
import io
from importlib import resources
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from hashlib import sha256

from .audit import wire
from .context import View, size


def _number(x):
    return type(x) in (float, int) and math.isfinite(x) and x >= 0


def _local(cmd, data=None):
    try:
        return subprocess.run(cmd, input=data, capture_output=True, check=True, timeout=45).stdout
    except subprocess.TimeoutExpired as exc:
        raise ValueError("local media operation timed out") from exc
    except subprocess.CalledProcessError as exc:
        problem = exc.stderr.decode("utf8", "replace")[:300]
        raise ValueError(f"local media operation failed: {problem}") from exc


def _decode(raw, ext, at, audio_until=None):
    # Seekable, private input for media containers whose index is stored at the end.
    with tempfile.TemporaryDirectory() as folder:
        src = Path(folder) / ("input" + ext)
        src.write_bytes(raw)
        cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
               "-protocol_whitelist", "file,pipe", "-format_whitelist", "mov,matroska,webm,avi,wav,mp3,flac,ogg",
               "-ss", str(at), "-i", str(src)]
        if audio_until is None:
            cmd += ["-map", "0:v:0", "-frames:v", "1", "-c:v", "png", "-f", "image2pipe", "pipe:1"]
        else:
            cmd += ["-map", "0:a:0", "-t", str(audio_until - at), "-ac", "1", "-ar", "16000",
                    "-c:a", "pcm_s16le", "-f", "s16le", "pipe:1"]
        decoded = _local(cmd)
    if not decoded:
        raise ValueError("no sample at requested time")
    return decoded


def _ocr(image, engine):
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    png = buf.getvalue()
    if engine == "windows":
        ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        resource = resources.files(__package__).joinpath("windows-ocr.ps1")
        with resources.as_file(resource) as script:
            cmd = [str(ps), "-NoProfile", "-NonInteractive", "-File", str(script)]
            return json.loads(_local(cmd, base64.b64encode(png)))
    if engine == "tesseract":
        tsv = _local(["tesseract", "stdin", "stdout", "tsv"], png).decode("utf8")
        grouped = {}
        for row in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
            if row["level"] != "5" or not row["text"].strip():
                continue
            key = tuple(row[k] for k in ("page_num", "block_num", "par_num", "line_num"))
            x, y, w, h = (int(row[f]) for f in ("left", "top", "width", "height"))
            item = grouped.setdefault(key, dict(text="", box=[x, y, x+w, y+h]))
            a, b, c, d = item["box"]
            item["box"] = [min(a, x), min(b, y), max(c, x+w), max(d, y+h)]
            item["text"] = (item["text"] + " " + row["text"]).strip()
        return dict(language="local default", lines=list(grouped.values()))
    raise ValueError("choose windows or tesseract for offline OCR")


def _visual(raw, ext, page, at):
    from PIL import Image
    if ext == ".pdf":
        import pypdfium2 as pdf
        if type(page) is not int or page < 1 or at is not None:
            raise ValueError("PDF requires a 1-based page")
        with pdf.PdfDocument(raw) as doc:
            if page > len(doc):
                raise ValueError("page outside document")
            sheet = doc[page - 1]
            bitmap = sheet.render(scale=2)
            try:
                return bitmap.to_pil().convert("RGB"), {"page": page, "renderDpi": 144}
            finally:
                bitmap.close()
                sheet.close()
    if page is not None:
        raise ValueError("page applies only to PDF")
    if ext in (".mp4", ".mkv", ".webm", ".avi", ".mov"):
        if not _number(at):
            raise ValueError("video requires a nonnegative frame time")
        raw = _decode(raw, ext, at)
        where = {"requestedSeconds": at, "stream": "video:0"}
    else:
        if at is not None:
            raise ValueError("time applies only to video")
        where = {"frame": 0}
    with Image.open(io.BytesIO(raw)) as image:
        rgba = image.convert("RGBA")
        rgb = Image.new("RGB", rgba.size, "white")
        rgb.paste(rgba, mask=rgba.getchannel("A"))
        return rgb, where


def _audio(raw, ext, start, end):
    from array import array
    if not (_number(start) and _number(end) and start < end <= start + 60):
        raise ValueError("select up to 60 seconds of audio")
    samples = array("h", _decode(raw, ext, start, end))
    if sys.byteorder == "big":
        samples.byteswap()
    # 100 ms windows. Labels are signal descriptions only, never speech recognition.
    runs, peak = [], max(map(abs, samples))
    for i in range(0, len(samples), 1600):
        window = samples[i:i + 1600]
        rms = math.sqrt(sum(v * v for v in window) / len(window)) / 32768
        state = "quiet" if rms < .00316227766 else "active"
        if runs and runs[-1]["state"] == state:
            runs[-1]["end"] = start + (i + len(window)) / 16000
        else:
            runs.append(dict(state=state, start=start + i / 16000, end=start + (i + len(window)) / 16000))
    return dict(title="Audio activity", start=start, requestedEnd=end, observedEnd=start + len(samples) / 16000,
                peak=peak / 32768, thresholdDbfs=-50, runs=runs, stream="audio:0")


def inspect_region(raw, ext, *, box=None, at=None, page=None, ocr=None, start=None, end=None):
    if start is not None or end is not None:
        if any(x is not None for x in (box, at, page, ocr)):
            raise ValueError("audio selection cannot include visual options")
        return _audio(raw, ext, start, end)
    image, where = _visual(raw, ext, page, at)
    w, h = image.size
    if box is None:
        box = [0, 0, w, h]
    if not isinstance(box, (list, tuple)) or len(box) != 4 or not all(type(x) is int for x in box):
        raise ValueError("expected four integer coordinates")
    x, y, right, bottom = box
    if not (0 <= x < right <= w and 0 <= y < bottom <= h):
        raise ValueError("box outside image")
    crop = image.crop(box)
    thumb = crop.copy()
    thumb.thumbnail((128, 128))
    palette = thumb.quantize(colors=4).convert("RGB").getcolors()
    colors = sorted(palette, key=lambda pair: (-pair[0], pair[1]))
    result = dict(title="Selected region", **where, box=list(box), canvas=[w, h],
                  colors=["#%02x%02x%02x" % c for _, c in colors],
                  pixelHash=sha256(crop.tobytes()).hexdigest())
    if ocr is not None:
        detected = _ocr(crop, ocr)
        for line in detected["lines"]:
            a, b, c, d = line["box"]
            line["box"] = [a + x, b + y, c + x, d + y]
        text = "\n".join(line["text"] for line in detected["lines"])
        result.update(ocr=ocr, language=detected["language"], lines=detected["lines"],
                      text=re.sub(r"(?<=[\u3400-\u9fff]) +(?=[\u3400-\u9fff])", "", text))
    return result


def main():
    p = argparse.ArgumentParser(description="Read a box, page, frame or audio interval from a local artifact")
    p.add_argument("path", type=Path)
    p.add_argument("--box", nargs=4, type=int, metavar=("X", "Y", "RIGHT", "BOTTOM"))
    p.add_argument("--page", type=int)
    p.add_argument("--at", type=float)
    p.add_argument("--audio", type=float, nargs=2, metavar=("START", "END"))
    p.add_argument("--ocr", choices=["windows", "tesseract"])
    p.add_argument("--budget", type=int, default=2048)
    p.add_argument("--encoding")
    p.add_argument("--cursor", type=json.loads)
    p.add_argument("--expect")
    args = p.parse_args()
    raw = args.path.read_bytes()
    fingerprint = sha256(raw).hexdigest()
    if args.expect and args.expect != fingerprint:
        p.error("stale input")
    measure = size
    if args.encoding:
        import tiktoken
        enc = tiktoken.get_encoding(args.encoding)
        measure = lambda s: len(enc.encode_ordinary(s))
    try:
        start, end = args.audio or (None, None)
        item = inspect_region(raw, args.path.suffix.lower(), box=args.box, at=args.at, page=args.page,
                              ocr=args.ocr, start=start, end=end)
        view = View(None, 0, {"@region": item}, ids=["@region"], fingerprint=fingerprint)
        sys.stdout.buffer.write(wire(view.page(args.budget, args.cursor, measure)).encode("utf8"))
    except (ValueError, OSError, ImportError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
