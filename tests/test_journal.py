from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from threading import Barrier
import unittest

from reference.audit import wire
from reference.journal import Journal, JournalError


class Persistence(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "状态 # 2.scar.db"
        self.data = {"s": {"start": 1, "end": 9}, "cut": {"at": 10}, "note": {"text": ""}}
        self.rules = [dict(id="r", mode="ended", item="s", boundary="cut", severity="error")]

    def test_reopen_restores_trace_and_undo(self):
        with Journal.create(self.path, self.data, self.rules, guard=True, infer=True) as d:
            old = d.read(["s"])
            d.write("user:me", old, {"s": {"start": 1, "end": 8}})
            d.write("agent:a", old, {"s": {"start": 1, "end": 7}})
            d.handover("user:me", "s", "user:other")
            d.write("agent:a", d.read(["cut"]), {"cut": {"at": 3}})
            d.write("agent:a", d.read(["s"]), {"s": {"start": 2, "end": 7}}, approval="user:other")
            self.assertEqual([x["kind"] for x in d.events()], ["write", "yielded", "handover", "yielded", "write"])
            self.assertEqual(d.state()["rev"], 3)
            state, events = d.state(), d.events()
        with Journal(self.path, audit_mode="verify") as d:
            self.assertEqual(d.state(), state)
            self.assertEqual(wire(d.events()), wire(events))
            with self.assertRaises(ValueError):
                d.write("agent:a", old, {"s": {}})
            self.assertEqual(d.explain("r")["result"]["evidence"]["end"], 7)
            self.assertEqual(d.undo()["rev"], 4)
            self.assertEqual(d.state()["elements"]["s"]["end"], 8)
            self.assertEqual(d.state()["owners"], {"s": "user:other"})
        with Journal(self.path) as d:
            self.assertEqual(d.undo()["rev"], 5)
            self.assertIsNone(d.undo())
            self.assertEqual(d.state()["elements"], self.data)
            self.assertEqual(d.state()["owners"], {"s": "user:other"})

    def test_two_sessions_refresh(self):
        with Journal.create(self.path, self.data, self.rules) as one, Journal(self.path) as two:
            view = one.read(["s"])
            self.assertTrue(two.write("agent:b", two.read(["s"]), {"s": {"start": 1, "end": 8}})["ok"])
            result = one.write("agent:a", view, {"s": {"start": 1, "end": 7}})
            self.assertEqual(result["code"], "STALE_REV")
            self.assertEqual(one.events(), two.events())
            self.assertEqual(two.state()["rev"], 1)

    def test_concurrent_writers_one_accept(self):
        with Journal.create(self.path, {}):
            pass
        barrier = Barrier(6, timeout=15)

        def submit(i):
            with Journal(self.path) as d:
                v = d.read(["value"])
                barrier.wait()
                return d.write("agent:a", v, {"value": {"n": i}})

        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(submit, range(6)))
        self.assertEqual(sum(r["ok"] for r in results), 1)
        with Journal(self.path) as d:
            self.assertEqual(len(d.events()), 6)
            self.assertEqual([e["seq"] for e in d.events()], list(range(1, 7)))

    def test_injected_storage_failure_has_no_visible_effect(self):
        with Journal.create(self.path, self.data) as d:
            old = d.state()
            view = d.read()
            d._db.execute("""CREATE TEMP TRIGGER fail_before_head BEFORE UPDATE ON head
                             BEGIN SELECT RAISE(ABORT, 'test fault'); END""")
            with self.assertRaises(sqlite3.IntegrityError):
                d.write("agent:a", view, {"note": {"text": "try"}})
            self.assertEqual(d.events(), [])
            self.assertEqual(d.state(), old)
            self.assertIsNone(d.undo())
            d._db.execute("DROP TRIGGER fail_before_head")
            self.assertEqual(d.write("agent:a", view, {"note": {"text": "again"}})["seq"], 1)
        with Journal(self.path) as d:
            self.assertEqual(len(d.events()), 1)

    def test_recovery_matches_in_memory_across_mixed_batches(self):
        from random import Random
        from reference.core import Document
        from reference.verify import _fixture, _patch
        options = _fixture(True, 2)
        rng = Random(633)
        expected = Document(**options, audit_mode="full")
        with Journal.create(self.path, **options):
            pass
        for _ in range(5):
            with Journal(self.path, audit_mode="verify") as j:
                self.assertEqual(wire(expected.events()), wire(j.events()))
                self.assertEqual(wire(expected.state()), wire(j.state()))
                for i in range(25):
                    if i == 10:
                        a, b = j.undo(), expected.undo()
                    elif i == 20:
                        a, b = j.restore(options["elements"]), expected.restore(options["elements"])
                    else:
                        patch = _patch(rng, 2, expected.state()["elements"])
                        who = rng.choice(["agent:a", "user:b", "agent:c"])
                        ids = sorted(patch)
                        a = j.write(who, j.read(ids), patch)
                        b = expected.write(who, expected.read(ids), patch)
                    self.assertEqual(wire(a), wire(b))
        with Journal(self.path) as final:
            self.assertEqual(wire(final.state()), wire(expected.state()))
            self.assertEqual(wire(final.events()), wire(expected.events()))
            while expected._undo:
                self.assertEqual(wire(final.undo()), wire(expected.undo()))
            self.assertEqual(wire(final.state()), wire(expected.state()))

    def test_incomplete_or_altered_history_fails_closed(self):
        for mode in ("remove", "edit", "origin"):
            path = self.path.with_name(mode + ".db")
            with Journal.create(path, self.data) as d:
                d.write("agent:a", d.read(), {"new": {}})
            db = sqlite3.connect(path)
            with db:
                if mode == "remove":
                    db.execute("DELETE FROM events")
                elif mode == "edit":
                    db.execute("UPDATE events SET body='{}'")
                else:
                    db.execute("UPDATE origin SET body='{}'")
            db.close()
            with self.subTest(mode=mode), self.assertRaises(JournalError):
                Journal(path)

    def test_exclusive_create_and_wrong_file(self):
        self.path.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            Journal.create(self.path, {})
        self.assertEqual(self.path.read_bytes(), b"keep")
        with self.assertRaises(FileNotFoundError):
            Journal(self.path.with_suffix(".none"))

    def test_restore_and_search_order(self):
        with Journal.create(self.path, self.data) as d:
            d.restore({"z": {"text": "match"}, "a": {"text": "match"}, "s": {}})
            self.assertEqual(d.read(query="match").page()["rows"][0]["id"], "z")
        with Journal(self.path) as d:
            self.assertEqual(d.read(query="match").page()["rows"][0]["id"], "z")
            self.assertEqual(d.undo()["rev"], 2)
            self.assertEqual(d.state()["elements"], self.data)

    def test_crash_before_commit_recovers_previous_revision(self):
        with Journal.create(self.path, self.data) as d:
            d.write("agent:a", d.read(), {"note": {"text": "committed"}})
        code = """
import os, sys
from reference.journal import Journal
d = Journal(sys.argv[1])
d._db.create_function('test_exit', 0, lambda: os._exit(37))
d._db.execute('CREATE TEMP TRIGGER stop BEFORE UPDATE ON head BEGIN SELECT test_exit(); END')
d.write('agent:b', d.read(), {'note': {'text': 'uncommitted'}})
"""
        child = subprocess.run([sys.executable, "-c", code, str(self.path)], capture_output=True, timeout=30)
        self.assertEqual(child.returncode, 37, child.stderr)
        with Journal(self.path) as d:
            self.assertEqual(d.state()["rev"], 1)
            self.assertEqual(d.state()["elements"]["note"]["text"], "committed")
            self.assertEqual(d.undo()["rev"], 2)
            self.assertEqual(d.state()["elements"], self.data)
