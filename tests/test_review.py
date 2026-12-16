from copy import deepcopy
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

from reference.captions import crossings, parse_srt, review_captions
from reference.review import review_project, review_view
from reference.timeline import Timeline
from reference.audit import wire

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class SceneReview(unittest.TestCase):
    def setUp(self):
        self.project = json.loads((EXAMPLES / "timeline.json").read_bytes())
        self.change = {"open": {"frames": 100}}

    def test_adjustment_rechecked_and_non_mutating(self):
        timeline = Timeline(self.project, audit_mode="verify")
        before = timeline.doc.state()
        result = timeline.review(self.change)
        self.assertEqual(result["audit"]["total"], 8)
        self.assertEqual(result["audit"]["evaluated"], 4)
        effects = {e["rule"]: e["after"]["evidence"] for e in result["effects"]}
        self.assertEqual(effects["end/ring"]["overBy"], 20)
        self.assertEqual(effects["end/title"]["overBy"], 10)
        self.assertEqual(effects["phase/rotorB"]["left"], -60)
        self.assertNotIn("end/ambience", effects)
        changed = result["alternative"]["changes"]
        self.assertEqual(changed["open"]["frames"], 100)
        self.assertEqual(changed["rotorC"]["phase"], 120)
        self.assertTrue(timeline.review(changed)["ok"])
        self.assertEqual(timeline.doc.state(), before)
        self.assertEqual(timeline.doc.events(), [])
        self.assertEqual(timeline.review(self.change), result)

    def test_unfixable_refusal_and_explicit_input(self):
        for change in ({"open": {"frames": 1}}, {"open": {"frames": 100}, "title": {"duration": 100}},
                       {"detail": {"layout": "wide"}}, {"open": {"frames": 100}, "rotorB": {"phase": 2}}):
            with self.subTest(change=change):
                result = review_project(self.project, change)
                self.assertFalse(result["ok"])
                self.assertNotIn("alternative", result)
        self.assertNotIn("alternative", review_project(self.project, self.change, suggest=False))

    def test_approval_not_assumed_for_repair(self):
        self.project["owners"] = {"title": "user:editor"}
        result = review_project(self.project, self.change)
        self.assertNotIn("alternative", result)
        result = review_project(self.project, {"title": {"duration": 20}})
        self.assertEqual(result["code"], "FOREIGN_OWNER")
        self.assertIsNone(result["audit"])

    def test_phase_wrap_and_reset(self):
        r = review_project(self.project, {"rotorA": {"speed": 6}})
        self.assertTrue(r["ok"])
        self.assertFalse(r["effects"])
        self.project["motions"][1]["reset"] = True
        r = review_project(self.project, self.change)
        self.assertNotIn("phase/rotorB", r["context"])
        self.assertNotIn("rotorB", r["alternative"]["changes"])

    def test_check_missing_duration_and_structural_edits(self):
        t = Timeline(self.project)
        for field in ("kind", "through", "shotId", "rate", "owner"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                t.review({"ring": {field: None}})
        self.project["cues"][0].pop("duration")
        with self.assertRaises(ValueError):
            Timeline(self.project)

    def test_late_start_does_not_clear_violation(self):
        r = review_project(self.project, {"open": {"frames": 10}})
        late = next(e for e in r["effects"] if e["rule"] == "end/title")
        self.assertEqual(late["after"]["code"], "DEADLINE_MISS")
        self.assertEqual(late["after"]["evidence"]["overBy"], 100)

    def test_duration_and_speed_are_inputs(self):
        r = review_project(self.project, {"bell": {"frames": 60}, "ring": {"rate": 2}})
        self.assertTrue(r["ok"])
        self.assertEqual(r["audit"]["rules"], ["end/ring"])
        self.assertEqual(r["audit"]["triggers"]["end/ring"], [["bell", "frames"], ["ring", "rate"]])

    def test_movie_fields_validated(self):
        for bad in (True, 0, 1.5, float("inf"), -1):
            with self.subTest(frames=bad), self.assertRaises(ValueError):
                Timeline(self.project).review({"open": {"frames": bad}})
        for item in (dict(self.project, unknown=1), dict(self.project, shots=[]),
                     dict(self.project, shots=self.project["shots"] * 2)):
            with self.assertRaises(ValueError):
                Timeline(item)

    def test_more_than_32_shots(self):
        data = {"shots": [{"id": str(i), "frames": 3} for i in range(67)],
                "cues": [dict(id="c", kind="caption", shotId="0", start=2, duration=199, through="66")]}
        r = Timeline(data, audit_mode="verify").review({"35": {"frames": 2}})
        self.assertEqual(r["effects"][0]["after"]["evidence"]["overBy"], 1)

    def test_generation_independent_of_iteration_order(self):
        mirror = deepcopy(self.project)
        for group in ("cues", "motions", "assets"):
            mirror[group].reverse()
        self.assertEqual(wire(review_project(mirror, self.change)), wire(review_project(self.project, self.change)))


class SubtitleReview(unittest.TestCase):
    def setUp(self):
        self.srt = (EXAMPLES / "captions.srt").read_bytes()
        self.cfg = json.loads((EXAMPLES / "cuts.json").read_bytes())

    def test_exact_and_intentional(self):
        r = review_captions(self.srt, self.cfg)
        self.assertEqual(r["coverage"]["violationsBefore"], 1)
        self.assertEqual(r["coverage"]["suppressedBefore"], 1)
        self.assertEqual(set(r["baseline"]), {"cue:2/B"})
        self.assertEqual(r["alternative"]["changes"], {"cue:2": {"end": 5000}})
        fixed = review_captions(self.srt, self.cfg, r["alternative"]["changes"])
        self.assertEqual(fixed["coverage"]["violationsAfter"], 0)
        self.assertEqual(fixed["effects"][0]["kind"], "resolved")

    def test_newly_crossed_and_multiple_cuts(self):
        r = review_captions(self.srt, self.cfg, {"cue:1": {"end": 7100}}, audit_mode="verify")
        self.assertEqual(r["coverage"]["violationsAfter"], 4)
        self.assertEqual(len(r["effects"]), 3)
        self.assertNotIn("alternative", r)
        r = review_captions(self.srt, self.cfg, {"cut:A": {"at": 2400}})
        self.assertEqual(r["alternative"]["changes"]["cue:1"]["end"], 2400)
        self.assertEqual(r["alternative"]["changes"]["cut:A"]["at"], 2400)
        self.assertIn("cue:2", r["alternative"]["changes"])

    def test_reference_all_pairs(self):
        rng = random.Random(12)
        for _ in range(200):
            cues = {f"cue:{i}": {"start": rng.randrange(100), "end": rng.randrange(100, 300)}
                    for i in range(10)}
            cuts = {str(i): rng.randrange(300) for i in range(30)}
            full = {(cue, k) for k, time in cuts.items() for cue, item in cues.items()
                    if item["start"] < time < item["end"]}
            self.assertEqual(crossings(cues, cuts), full)
        with self.assertRaises(ValueError):
            crossings({"a": {"start": 0, "end": 2}}, {"A": 1}, limit=0)

    def test_srt_failures(self):
        for data in (b"", b"1\n00:01:00,010 --> 00:00:00,000\na", self.srt + b"\n\n" + self.srt,
                     b"1\n00:70:01,000 --> 01:00:00,000\na", self.srt + b"00:00:09,000 --> 00:00:10,000"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                parse_srt(data)
        for cfg in ({"cuts": {"x": False}}, {"cuts": {"x": 1}, "allow": [["cue:1", "y"]]}):
            with self.assertRaises(ValueError):
                review_captions(self.srt, cfg)

    def test_utf8_crlf_and_multiline(self):
        raw = "12\r\n01:02:03.456 --> 01:02:05.998\r\n第一行\r\n第二行".encode("utf-8-sig")
        item = parse_srt(raw)["cue:12"]
        self.assertEqual(item["start"], 3723456)
        self.assertEqual(item["text"], "第一行\n第二行")


class ReviewCLI(unittest.TestCase):
    def test_cli_readonly_and_bound_to_source(self):
        with tempfile.TemporaryDirectory() as root:
            paths = []
            for name in ("timeline.json", "shorten.json"):
                tmp = Path(root) / name
                tmp.write_bytes((EXAMPLES / name).read_bytes())
                paths.append(tmp)
            args = [sys.executable, "-m", "reference.review", str(paths[0]), "--changes", str(paths[1]),
                    "--budget", "512", "--verify"]
            raw = subprocess.check_output(args)
            self.assertLessEqual(len(raw), 512)
            page = json.loads(raw)
            self.assertFalse(page["rows"][0]["value"]["wouldAccept"])
            self.assertEqual(len(list(Path(root).iterdir())), 2)
            for path in paths:
                self.assertEqual(path.read_bytes(), (EXAMPLES / path.name).read_bytes())
            paths[1].write_bytes(b'{"open":{"frames":99}}')
            with self.assertRaises(ValueError):
                review_view(*paths, verify=True).page(512, page["next"])

    def test_raw_document_patch_replacement(self):
        r = review_project({"elements": {"x": {"t": 3}, "y": {"t": 3}},
                            "rules": [{"id": "t", "mode": "continuous", "field": "t", "left": "x", "right": "y"}]},
                           {"x": {"v": 2}})
        self.assertEqual(r["effects"][0]["after"]["code"], "UNDER_CARRY")
        self.assertTrue(r["ok"])
