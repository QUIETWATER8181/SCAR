"""Read-only projections for local files. No macros, embedded instructions or writes."""
import csv
import io
import json
import re
import struct
import subprocess
import wave
import zipfile
from hashlib import sha256
from pathlib import Path
from .audit import wire


def text_blocks(text):
    current, title, start = [], "Introduction", 1
    for i, line in enumerate(text.splitlines(keepends=True), 1):
        heading = re.match(r"^#{1,6}\s+(.+)", line)
        if current and (heading or len(current) >= 48):
            yield f"line:{start}", dict(title=title, text="".join(current))
            start, current = i, []
        if heading:
            title = heading[1]
        current.append(line)
    if current:
        yield f"line:{start}", dict(title=title, text="".join(current))


def office(data, ext):
    if ext == ".docx":
        import docx
        doc = docx.Document(data)
        for i, p in enumerate(doc.paragraphs, 1):
            yield f"p:{i}", dict(title=p.style.name, text=p.text)
        for n, table in enumerate(doc.tables, 1):
            for i, row in enumerate(table.rows, 1):
                yield f"table:{n}:{i}", dict(cells=[cell.text for cell in row.cells])
    elif ext == ".pptx":
        import pptx
        for i, slide in enumerate(pptx.Presentation(data).slides, 1):
            for shape in slide.shapes:
                entry = dict(title=shape.name, boxEmu=[shape.left, shape.top, shape.width, shape.height])
                if shape.has_text_frame:
                    entry["text"] = shape.text
                if shape.has_table:
                    entry["cells"] = [[c.text for c in r.cells] for r in shape.table.rows]
                yield f"slide:{i}:{shape.shape_id}", entry
    elif ext == ".xlsx":
        import openpyxl
        book = openpyxl.load_workbook(data, read_only=True, data_only=False, keep_links=False)
        try:
            for n, sheet in enumerate(book, 1):
                for i, row in enumerate(sheet.values, 1):
                    if any(x is not None for x in row):
                        yield f"sheet:{n}:{i}", dict(title=sheet.title,
                                                       cells=[str(x) if x is not None else None for x in row])
        finally:
            book.close()
    else:
        from pypdf import PdfReader
        for i, page in enumerate(PdfReader(data).pages, 1):
            text = page.extract_text() or ""
            yield f"page:{i}", dict(text=text, requiresVision=not text.strip())


def media(data, ext):
    if ext in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"):
        from PIL import Image
        with Image.open(data) as im:
            w, h = im.size
            yield "image", dict(title=im.format, width=w, height=h, frames=getattr(im, "n_frames", 1),
                                projection="first frame, raw coordinates")
            for y in range(min(h, 3)):
                for x in range(min(w, 3)):
                    box = [x*w//min(w, 3), y*h//min(h, 3),
                           (x+1)*w//min(w, 3), (y+1)*h//min(h, 3)]
                    tile = im.crop(box).convert("RGBA")
                    yield f"tile:{x}:{y}", dict(box=box, meanRGBA=list(tile.resize((1, 1), Image.Resampling.BOX)
                                                                      .getpixel((0, 0))),
                                                hash=sha256(tile.tobytes()).hexdigest())
    elif ext == ".wav":
        with wave.open(data, "rb") as f:
            rate, channels, width = f.getframerate(), f.getnchannels(), f.getsampwidth()
            yield "audio", dict(hz=rate, channels=channels, sampleBytes=width, frames=f.getnframes())
            for start in range(0, f.getnframes(), rate):
                block = f.readframes(rate)
                if not block:
                    raise ValueError("truncated WAV")
                entry = dict(start=start/rate, end=(start+len(block)//(channels*width))/rate,
                             hash=sha256(block).hexdigest())
                if width == 2:
                    entry["peak"] = max(abs(x[0]) for x in struct.iter_unpack("<h", block)) / 32768
                yield f"audio:{start}", entry
    else:
        probe = subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "pipe",
                                "-format_whitelist", "mov,mp3,matroska,webm,flac,ogg,avi",
                                "-show_entries", "stream=index,codec_type,codec_name,width,height,"
                                "avg_frame_rate,sample_rate,channels,duration:format=duration,format_name",
                                "-of", "json", "-i", "pipe:0"],
                               input=data.getvalue(), capture_output=True, check=True, timeout=30)
        meta = json.loads(probe.stdout)
        yield "container", meta.get("format", {})
        for stream in meta.get("streams", []):
            yield f"stream:{stream['index']}", stream


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def project(path):
    """IDs are snapshot-local. Always compare the raw fingerprint on file reopen."""
    path = Path(path)
    raw = path.read_bytes()
    return sha256(raw).hexdigest(), project_bytes(path.suffix.lower(), raw)


def project_bytes(ext, raw):
    """Project exactly the bytes fingerprinted by the caller."""
    data = io.BytesIO(raw)
    if ext in (".docx", ".pptx", ".xlsx", ".pdf"):
        rows = dict(office(data, ext))
    elif ext == ".json":
        root = json.loads(raw, object_pairs_hook=unique)
        if isinstance(root, dict):
            items = root.items()
        elif isinstance(root, list):
            items = enumerate(root)
        else:
            items = [("$", root)]
        rows = {}
        for key, obj in items:
            # Preserve direct addressability of large collections with stable IDs.
            if (isinstance(obj, list) and obj and
                    all(isinstance(v, dict) and isinstance(v.get("id"), str) and v["id"] for v in obj)
                    and len({v["id"] for v in obj}) == len(obj)):
                for pos, item in enumerate(obj):
                    rows["item:" + wire([key, item["id"]])] = dict(title=str(key), position=pos, value=item)
            else:
                rows["key:" + str(key)] = dict(value=obj)
    elif ext in (".csv", ".tsv"):
        table = csv.reader(io.TextIOWrapper(data, encoding="utf-8-sig", newline=""),
                           delimiter="," if ext == ".csv" else "\t")
        rows = {f"row:{i}": dict(cells=row) for i, row in enumerate(table, 1)}
    elif ext in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".wav", ".mp3",
                 ".mp4", ".mov", ".m4a", ".mkv", ".webm", ".flac", ".ogg", ".avi"):
        rows = dict(media(data, ext))
    elif ext == ".zip":
        with zipfile.ZipFile(data) as z:
            rows = {f"member:{i}": dict(title=e.filename, bytes=e.file_size, crc=e.CRC)
                    for i, e in enumerate(z.infolist(), 1)}
    elif ext in (".md", ".txt", ".rst", ".py", ".js", ".ts", ".xml", ".html", ".srt", ".log"):
        rows = dict(text_blocks(raw.decode("utf-8-sig")))
    else:
        rows = {"file": dict(extension=ext, bytes=len(raw), coverage="metadata only")}
    return rows
