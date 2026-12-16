import io
from importlib.util import find_spec
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
import wave
from unittest.mock import patch

from reference.index import Index
from reference.region import inspect_region

PIL = find_spec("PIL")
FFMPEG = shutil.which("ffmpeg")


def image_bytes():
    from PIL import Image
    im = Image.new("RGB", (100, 60), "blue")
    im.paste("red", (0, 0, 50, 60))
    f = io.BytesIO()
    im.save(f, format="PNG")
    return f.getvalue()


class Regions(unittest.TestCase):
    @unittest.skipUnless(PIL, "Pillow")
    def test_region_and_projection_invalidation(self):
        raw = image_bytes()
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "frame.png"
            p.write_bytes(raw)
            with Index(p.with_suffix(".sqlite")) as index:
                a = index.sync({"img": p}, selections={"img": {"box": [0, 0, 50, 60]}})
                red = index.view(ids=["img#@region"]).page()["rows"][0]["value"]
                self.assertEqual(red["colors"], ["#ff0000"])
                b = index.sync({"img": p}, selections={"img": {"box": [50, 0, 100, 60]}})
                self.assertNotEqual(a["source"], b["source"])
                self.assertEqual(b["recordsWritten"], 1)
                self.assertEqual(index.view(query="0000ff").page()["count"], 1)
                with self.assertRaises(ValueError):
                    index.sync({"img": p}, selections={"img": {"box": [-5, 0, 50, 60]}})
                self.assertEqual(index.view().fingerprint, b["source"])

    @unittest.skipUnless(PIL, "Pillow")
    def test_local_boxes_chinese_and_index(self):
        mock = {"language": "zh", "lines": [{"text": "检 索 AB", "box": [3, 4, 40, 15]}]}
        with tempfile.TemporaryDirectory() as folder, patch("reference.region._ocr", return_value=mock):
            p = Path(folder) / "label.png"
            p.write_bytes(image_bytes())
            with Index(p.with_suffix(".db")) as index:
                index.sync({"img": p}, selections={"img": {"ocr": "windows", "box": [50, 10, 100, 60]}})
                hit = index.view(query="检索").page()
                self.assertEqual(hit["rows"][0]["id"], "img#@region")
                exact = index.view(ids=["img#@region"]).page()["rows"][0]["value"]
                self.assertEqual(exact["lines"][0]["box"], [53, 14, 90, 25])

    @unittest.skipUnless(PIL and find_spec("pypdfium2") and find_spec("reportlab"), "PDF renderer")
    def test_pdf(self):
        from reportlab.pdfgen.canvas import Canvas
        f = io.BytesIO()
        c = Canvas(f, pagesize=(200, 100))
        c.showPage()
        c.drawString(10, 25, "Project")
        c.save()
        item = inspect_region(f.getvalue(), ".pdf", page=2)
        self.assertEqual(item["canvas"], [400, 200])
        self.assertGreater(len(item["colors"]), 1)

    @unittest.skipUnless(PIL and FFMPEG, "Pillow and FFmpeg")
    def test_video_seek(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "two.mp4"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                            "color=c=red:s=96x64:r=10:d=1", "-f", "lavfi", "-i",
                            "color=c=blue:s=96x64:r=10:d=1", "-filter_complex", "concat=n=2:v=1:a=0",
                            "-c:v", "mpeg4", str(p)], check=True)
            red = inspect_region(p.read_bytes(), ".mp4", at=0.2)
            blue = inspect_region(p.read_bytes(), ".mp4", at=1.5)
            self.assertGreater(int(red["colors"][0][1:3], 16), 230)
            self.assertGreater(int(blue["colors"][0][-2:], 16), 230)
            with self.assertRaises(ValueError):
                inspect_region(p.read_bytes(), ".mp4", at=10)

    @unittest.skipUnless(FFMPEG, "FFmpeg")
    def test_audio_window(self):
        f = io.BytesIO()
        with wave.open(f, "wb") as out:
            out.setparams((1, 2, 16000, 0, "NONE", "NONE"))
            out.writeframes(bytes(32000) + struct.pack("<hh", 8000, -8000) * 8000)
        data = inspect_region(f.getvalue(), ".wav", start=.5, end=1.5)
        self.assertEqual([x["state"] for x in data["runs"]], ["quiet", "active"])
        self.assertAlmostEqual(data["runs"][1]["start"], 1.0)
        with self.assertRaises(ValueError):
            inspect_region(f.getvalue(), ".wav", start=0, end=61)

    @unittest.skipUnless(os.getenv("SCAR_TEST_WINDOWS_OCR") and PIL, "opt-in Windows OCR")
    def test_real_windows_ocr(self):
        from PIL import Image, ImageDraw, ImageFont
        im = Image.new("RGB", (800, 140), "white")
        draw = ImageDraw.Draw(im)
        font = ImageFont.truetype("msyh.ttc", 55)
        draw.text((8, 18), "OMIT", font=font, fill="black")
        draw.text((230, 18), "状态收敛 SCAR 123", font=font, fill="black")
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        got = inspect_region(buf.getvalue(), ".png", box=[215, 0, 800, 140], ocr="windows")
        self.assertIn("状态收敛", got["text"])
        self.assertIn("123", got["text"])
        self.assertNotIn("OMIT", got["text"])
        self.assertGreaterEqual(got["lines"][0]["box"][0], 215)
