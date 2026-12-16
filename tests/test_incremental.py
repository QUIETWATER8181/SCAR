import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from reference.index import Index
from reference.context import View
from reference.files import project


class Incremental(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "index.db"
        self.data = self.root / "table.csv"
        self.data.write_bytes("x,设备红色\nb,Beta\n".encode())
        self.other = self.root / "links.json"
        self.other.write_bytes(b'{"z":{"$ref":"table#row:1"}}')
        self.files = dict(table=self.data, links=self.other)

    def test_refresh_and_deletion(self):
        with Index(self.db) as idx:
            old = idx.sync(self.files)
            self.assertEqual(old["recordsWritten"], 3)
            self.assertEqual(idx.scope(["links#key:z"])["ids"], ["links#key:z", "table#row:1"])
            self.assertEqual(idx.scope(["table#row:1"], downstream=True)["ids"], ["links#key:z", "table#row:1"])
            self.assertEqual(idx.view(query="设备红").page()["count"], 1)
            self.assertEqual(idx.view(query="红色").page()["count"], 1)
        with Index(self.db) as idx:
            with patch("reference.index.project_bytes", side_effect=AssertionError("should reuse")):
                self.assertEqual(idx.sync(self.files)["source"], old["source"])
            stat = self.data.stat()
            self.data.write_bytes("x,设备蓝色\nb,Beta\n".encode())
            os.utime(self.data, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            r = idx.sync(self.files)
            self.assertEqual(r["recordsWritten"], 1)
            self.assertEqual(r["parsed"], ["table"])
            self.assertEqual(idx.view(query="设备红").page()["count"], 0)
            self.assertEqual(idx.view(query="设备蓝").page()["count"], 1)
            self.assertEqual(idx.view(since=1).page()["count"], 2)
            with self.assertRaises(ValueError):
                idx.view(ids=["table#row:1"], expect=old["source"])
            idx.sync({}, drop=["table"])
            self.assertTrue(idx.scope(["links#key:z"])["globalRead"])
            self.assertEqual(idx.view(query="Beta").page()["count"], 0)
            changes = idx.view(since=2).page()
            self.assertEqual(changes["count"], 3)
            self.assertTrue(all(x["value"]["removed"] for x in changes["rows"]))
            self.assertEqual(idx.sync({"table": self.data})["recordsWritten"], 2)
            self.assertEqual(idx.view(query="Beta").page()["count"], 1)

    def test_transaction_rolls_back_and_cursor_is_bound(self):
        with Index(self.db) as idx:
            first = idx.sync(self.files)
            cursor = idx.view().page(320)["next"]
            self.other.write_bytes(b'{"foo":"bar"}')
            broken = self.root / "bad.json"
            broken.write_bytes(b"{{")
            with self.assertRaises(ValueError):
                idx.sync({"links": self.other, "z": broken})
            self.assertEqual(idx.view().fingerprint, first["source"])
            self.assertIsNotNone(idx.view().page(320, cursor))
            idx.sync(self.files)
            with self.assertRaises(ValueError):
                idx.view().page(320, cursor)
            self.assertEqual(idx.view(query="bar").page()["count"], 1)

    def test_unprojected_changes(self):
        p = self.root / "bytes.bin"
        p.write_bytes(b"abc")
        with Index(self.db) as idx:
            one = idx.sync(dict(raw=p))
            p.write_bytes(b"xyz")
            two = idx.sync(dict(raw=p))
            self.assertEqual(two["recordsWritten"], 0)
            self.assertNotEqual(one["source"], two["source"])
            self.assertEqual(idx.view(since=1).page()["rows"][0]["id"], "raw#@source")

    def test_search_parity(self):
        self.data.write_bytes('straße,Case\na,Blue sky\nb,文件夹\naaa,😀bar\n'.encode())
        expected = {"table#" + k: v for k, v in project(self.data)[1].items()}
        for mode in (False, True):
            with Index(self.root / f"search-{mode}.db", trigram=mode) as idx:
                idx.sync(dict(table=self.data))
                for text in ("STRASSE", "蓝", "文件夹", "sky", "sKy aa", '"files"', "😀bar", "cells", "b,"):
                    a = idx.view(query=text).page(8192)
                    b = View(None, 1, expected, query=text).page(8192)
                    self.assertEqual(a["rows"], b["rows"], text)

    def test_unknown_database_and_invalid_alias(self):
        with sqlite3.connect(self.db) as db:
            db.execute("CREATE TABLE keepme(x)")
        db.close()
        with self.assertRaises(ValueError):
            Index(self.db)
        with Index(self.root / "safe.db") as idx:
            with self.assertRaises(ValueError):
                idx.sync({"foo#bar": self.other})

    def test_source_marker_and_code_scope(self):
        py = self.root / "mini.py"
        py.write_text("x = 1")
        with Index(self.db) as idx:
            idx.sync({"logic": py})
            self.assertTrue(idx.scope(["logic#line:1"])["globalRead"])
            source = idx.view(catalog=True).page()["rows"][0]
            self.assertEqual(idx.view(ids=[source["id"]]).page()["rows"][0], source)
            self.assertFalse(idx.scope(["logic#@source"])["missing"])

    def test_cli(self):
        cmd = [sys.executable, "-m", "reference.index", str(self.db)]
        status = json.loads(subprocess.check_output(cmd + ["sync", "--add", "x", str(self.other)]))
        result = json.loads(subprocess.check_output(cmd + ["read", "--expect", status["source"], "--id", "x#key:z"]))
        self.assertEqual(result["rows"][0]["value"]["value"]["$ref"], "table#row:1")
