"""Optional integrations. Always use temporary synthetic inputs."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
import zipfile
from importlib.util import find_spec
from pathlib import Path
from reference.files import project

class Formats(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_structured(self):
        path = self.root / "a.json"
        path.write_text('{"layers":[{"id":"A","v":1},{"id":"B","v":2}]}')
        self.assertEqual(project(path)[1]['item:["layers","B"]']["value"]["v"], 2)
        path.write_text('{"layers":1,"layers":2}')
        with self.assertRaises(ValueError):
            project(path)
        p = self.root / "a.csv"
        p.write_text('x,"b,c"\n')
        self.assertEqual(project(p)[1]["row:1"]["cells"][1], "b,c")
        p = self.root / "a.zip"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("test.txt", "abc")
        self.assertEqual(project(p)[1]["member:1"]["bytes"], 3)

    def test_cli_stale_file(self):
        p = self.root / "a.md"
        p.write_text("# A\nhappy")
        args = [sys.executable, "-m", "reference", str(p)]
        stamp = json.loads(subprocess.check_output(args))["source"]
        args.extend(["--expect", stamp, "--id", "line:1"])
        self.assertIn("happy", json.loads(subprocess.check_output(args))["rows"][0]["value"]["text"])
        p.write_text("# B\nother")
        self.assertIn(b"source has changed", subprocess.run(args, capture_output=True).stderr)

    def test_audio(self):
        p = self.root / "a.wav"
        with wave.open(str(p), "wb") as out:
            out.setparams((1, 2, 8000, 0, "NONE", "NONE"))
            out.writeframes(b"\x00\x00"*8000 + b"\x00\x40"*100)
        rows = project(p)[1]
        self.assertEqual(rows["audio:0"]["peak"], 0)
        self.assertEqual(rows["audio:8000"]["peak"], 0.5)

    @unittest.skipUnless(find_spec("PIL"), "Pillow")
    def test_tiles(self):
        from PIL import Image
        p = self.root / "i.png"
        im = Image.new("RGB", (9, 9), (0, 0, 255))
        im.save(p)
        a = project(p)[1]
        im.putpixel((8, 8), (1, 2, 3))
        im.save(p)
        b = project(p)[1]
        self.assertEqual([k for k in b if a[k] != b[k]], ["tile:2:2"])
        from reference.context import View
        diff = View(None, 0, b, fingerprint="new", previous=("old", a)).page()
        self.assertEqual(diff["count"], 1)
        self.assertEqual(diff["rows"][0]["id"], "tile:2:2")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg")
    def test_streams(self):
        p = self.root / "v.mp4"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                        "color=blue:s=64x48:d=0.2", "-c:v", "mpeg4", "-movflags", "+faststart", str(p)],
                       check=True)
        self.assertEqual(project(p)[1]["stream:0"]["width"], 64)

    @unittest.skipUnless(find_spec("docx"), "python-docx")
    def test_docx(self):
        import docx
        p = self.root / "a.docx"
        doc = docx.Document()
        doc.add_paragraph("Test")
        doc.add_table(rows=1, cols=1).cell(0, 0).text = "Cell"
        doc.save(p)
        rows = project(p)[1]
        self.assertEqual(rows["p:1"]["text"], "Test")
        self.assertEqual(rows["table:1:1"]["cells"], ["Cell"])

    @unittest.skipUnless(find_spec("pptx"), "python-pptx")
    def test_pptx(self):
        import pptx
        p = self.root / "a.pptx"
        doc = pptx.Presentation()
        slide = doc.slides.add_slide(doc.slide_layouts[0])
        slide.shapes.title.text = "Test"
        doc.save(p)
        self.assertIn("Test", [x.get("text") for x in project(p)[1].values()])

    @unittest.skipUnless(find_spec("openpyxl"), "openpyxl")
    def test_xlsx(self):
        import openpyxl
        p = self.root / "a.xlsx"
        book = openpyxl.Workbook()
        book.active.append([1, "=A1+2"])
        book.save(p)
        self.assertEqual(project(p)[1]["sheet:1:1"]["cells"][1], "=A1+2")

    @unittest.skipUnless(find_spec("pypdf") and find_spec("reportlab"), "pypdf and reportlab")
    def test_pdf(self):
        from reportlab.pdfgen.canvas import Canvas
        p = self.root / "a.pdf"
        c = Canvas(str(p))
        c.drawString(40, 300, "Test")
        c.save()
        self.assertIn("Test", project(p)[1]["page:1"]["text"])
