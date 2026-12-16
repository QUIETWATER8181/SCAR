import json
from importlib.util import find_spec
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from reference.index import Index
from reference.linked import review_refresh, review_page


ROOT = Path(__file__).resolve().parents[1] / "examples"


class BoundReview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.index = Index(self.root / "linked.scar.db")
        self.addCleanup(self.index.close)
        self.policy = json.loads((ROOT / "linked.json").read_bytes())
        self.base = {"parts": ROOT / "parts.csv", "card": ROOT / "card.json"}
        self.change = dict(self.base, parts=ROOT / "parts-next.csv")
        self.fixed = dict(self.change, card=ROOT / "card-next.json")
        self.initial = self.index.sync(self.base)

    def test_moved_row_detects_mismatch_rolls_back(self):
        r = review_refresh(self.index, self.policy, self.change, verify=True)
        self.assertEqual(r["changed"], ["line"])
        self.assertEqual(r["before"]["line"], "parts#row:2")
        self.assertEqual(r["after"]["line"], "parts#row:3")
        self.assertFalse(r["eligible"])
        self.assertEqual(r["blocked"], ["total"])
        self.assertEqual(r["findings"]["total"]["evidence"], {"left": 63, "right": 60})
        self.assertEqual(r["effects"][0]["kind"], "introduced")
        with self.assertRaises(ValueError):
            review_refresh(self.index, self.policy, self.change, commit=r["receipt"])
        self.assertEqual(self.index.view().fingerprint, self.initial["source"])
        self.assertEqual(self.index.view(query="21").page()["count"], 0)

    def test_clean_preview_pinned_and_committed(self):
        clean = review_refresh(self.index, self.policy, self.fixed)
        self.assertTrue(clean["eligible"])
        self.assertEqual(clean["effects"], [])
        self.assertFalse(clean["committed"])
        self.assertEqual(self.index.view().rev, 1)
        result = review_refresh(self.index, self.policy, self.fixed, commit=clean["receipt"], verify=True)
        self.assertTrue(result["committed"])
        self.assertEqual(self.index.view().rev, 2)
        self.assertEqual(self.index.view().fingerprint, clean["candidate"])
        with self.assertRaises(ValueError):
            review_refresh(self.index, self.policy, self.fixed, commit=clean["receipt"])

    def test_policy_and_file_races(self):
        initial = review_refresh(self.index, self.policy, self.fixed)
        self.policy["rules"][0]["epsilon"] = .01
        with self.assertRaises(ValueError):
            review_refresh(self.index, self.policy, self.fixed, commit=initial["receipt"])
        current = review_refresh(self.index, self.policy, self.fixed)
        p = self.root / "card.json"
        p.write_text('{"total":63,"extra":1}')
        with self.assertRaises(ValueError):
            review_refresh(self.index, self.policy, dict(self.fixed, card=p), commit=current["receipt"])
        self.assertEqual(self.index.view().rev, 1)

    def test_unknown_duplicate_and_empty_cell_are_ineligible(self):
        p = self.root / "new.csv"
        for raw in ("x,y,z\n", "SKU007,3,20\nSKU007,3,20\n", "SKU007,3,NaN\n", "SKU007,3,false\n"):
            p.write_bytes(raw.encode())
            r = review_refresh(self.index, self.policy, dict(self.base, parts=p))
            self.assertIn("line", r["issues"])
            self.assertFalse(r["eligible"])
            self.assertEqual(r["findings"]["total"]["code"], "UNVERIFIED")
            self.assertEqual(self.index.view().rev, 1)

    def test_row_move_only(self):
        p = self.root / "moved.csv"
        p.write_bytes(b"SKU008,1,18\nother,3,21\nSKU007,3,20")
        r = review_refresh(self.index, self.policy, dict(self.base, parts=p))
        self.assertEqual(r["evaluated"], 0)
        self.assertTrue(r["eligible"])
        self.assertNotEqual(r["before"], r["after"])
        self.assertNotEqual(r["source"], r["candidate"])

    def test_all_sources_and_rules_checked(self):
        with self.assertRaises(ValueError):
            review_refresh(self.index, self.policy, {"parts": self.change["parts"]})
        self.policy["rules"][0]["right"] = "misspelled"
        with self.assertRaises(ValueError):
            review_refresh(self.index, self.policy, self.fixed)
        self.assertEqual(self.index.view().rev, 1)

    def test_pagination_and_sources_not_written(self):
        data = {p: p.read_bytes() for p in self.fixed.values()}
        a = review_refresh(self.index, self.policy, self.change)
        b = review_refresh(self.index, self.policy, self.fixed)
        page = review_page(a, 512)
        self.assertIsNotNone(page["next"])
        with self.assertRaises(ValueError):
            review_page(b, 512, page["next"])
        review_refresh(self.index, self.policy, self.fixed, commit=b["receipt"])
        for path, raw in data.items():
            self.assertEqual(raw, path.read_bytes())

    @unittest.skipUnless(find_spec("openpyxl") and find_spec("pptx"), "office adapters")
    def test_workbook_to_slide_moved_row_and_shape(self):
        from openpyxl import Workbook
        from pptx import Presentation
        from pptx.util import Inches
        book, deck = self.root / "sample.xlsx", self.root / "sample.pptx"

        def write_workbook(qty):
            w = Workbook()
            w.active.append(["ID", "Quantity", "Unit"])
            if qty != 3:
                w.active.append(["Other", 1, 2])
            w.active.append(["SKU007", qty, 20])
            w.save(book)

        def write_deck(amount):
            p = Presentation()
            slide = p.slides.add_slide(p.slide_layouts[6])
            if amount != 60:
                slide.shapes.add_textbox(Inches(4), Inches(1), Inches(2), Inches(1)).text = "remark"
            shape = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(2), Inches(1))
            shape.name = "total"
            shape.text = str(amount)
            p.save(deck)

        paths = dict(parts=book, card=deck)
        write_workbook(3)
        write_deck(60)
        self.index.sync(paths)
        self.policy["bindings"]["line"]["match"]["prefix"] = "sheet:1:"
        self.policy["bindings"]["display"] = {
            "match": {"source": "card", "prefix": "slide:1:", "path": ["title"], "equals": "total"},
            "fields": {"amount": {"path": ["text"], "as": "number"}}}
        write_workbook(4)
        report = review_refresh(self.index, self.policy, paths, verify=True)
        self.assertFalse(report["eligible"])
        self.assertEqual(report["findings"]["total"]["evidence"], {"left": 80, "right": 60})
        write_deck(80)
        report = review_refresh(self.index, self.policy, paths, verify=True)
        self.assertTrue(report["eligible"])
        self.assertNotEqual(report["before"]["line"], report["after"]["line"])
        self.assertNotEqual(report["before"]["display"], report["after"]["display"])

    @unittest.skipUnless(os.getenv("SCAR_TEST_WINDOWS_OCR") and find_spec("PIL"), "opt-in Windows OCR")
    def test_actual_ocr_to_csv(self):
        from PIL import Image, ImageDraw, ImageFont
        p = self.root / "image.png"
        rgb = Image.new("RGB", (410, 150), "white")
        draw = ImageDraw.Draw(rgb)
        draw.text((5, 15), "999", font=ImageFont.truetype("msyh.ttc", 75), fill="black")
        draw.text((242, 15), "123", font=ImageFont.truetype("msyh.ttc", 75), fill="black")
        rgb.save(p)
        prices = self.root / "image-values.csv"
        prices.write_bytes(b"SKU007,3,41")
        sources = dict(parts=prices, card=p)
        selections = {"card": {"box": [210, 0, 410, 150], "ocr": "windows"}}
        self.index.sync(sources, selections=selections)
        self.policy["bindings"]["display"] = {
            "id": "card#@region", "fields": {"amount": {"path": ["text"], "as": "number"}}}
        self.assertTrue(review_refresh(self.index, self.policy, sources, selections=selections)["eligible"])
        prices.write_bytes(b"SKU007,4,41")
        result = review_refresh(self.index, self.policy, sources, selections=selections)
        self.assertEqual(result["findings"]["total"]["evidence"], {"left": 164, "right": 123})

    def test_cli_preview(self):
        args = [sys.executable, "-m", "reference.linked", str(self.index.path), str(ROOT / "linked.json")]
        for k, p in self.fixed.items():
            args += ["--add", k, str(p)]
        page = json.loads(subprocess.check_output(args))
        summary = page["rows"][0]["value"]
        self.assertTrue(summary["eligible"])
        self.assertEqual(self.index.view().rev, 1)
        response = json.loads(subprocess.check_output(args + ["--commit", summary["receipt"]]))
        self.assertTrue(response["committed"])
        self.assertEqual(self.index.view().rev, 2)
