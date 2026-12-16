"""Independent integer/decimal references for timeline semantics."""
from decimal import Decimal
from random import Random
import unittest

from reference.observations import phase_at, play_frames
from reference.timeline import Timeline


class TemporalOracle(unittest.TestCase):
    def test_playback_end_exactly_on_cut(self):
        spec = {"shots": [{"id": "a", "frames": 30}], "assets": [{"id": "bell", "frames": 21}],
                "cues": [{"id": "ring", "kind": "sound", "shotId": "a", "assetId": "bell",
                          "start": 0, "rate": .7}]}
        t = Timeline(spec, audit_mode="verify")
        result = t.doc.explain("end/ring")["result"]
        self.assertEqual(result["code"], "OK")
        self.assertEqual(result["evidence"]["end"], 30)
        report = t.review({"a": {"frames": 29}})
        self.assertEqual(report["effects"][0]["after"]["evidence"]["overBy"], 1)
        self.assertNotIn("alternative", report)

    def test_decimal_rates_vs_integer_arithmetic(self):
        for frames in range(1, 101):
            for hundredths in range(5, 250, 5):
                expected = (frames * 100 + hundredths - 1) // hundredths
                self.assertEqual(play_frames(frames, hundredths / 100), expected)

    def test_phase_after_many_turns(self):
        rng = Random(931)
        for _ in range(1000):
            phase = rng.randint(-35999, 35999) / 100
            speed = rng.randint(-36000, 36000) / 100
            steps = rng.randint(0, 10**9)
            expected = Decimal(str(phase)) + Decimal(str(speed)) * steps
            expected = (expected % 360 + 360) % 360
            self.assertAlmostEqual(phase_at(phase, speed, steps), float(expected), places=10)

    def test_generated_story_and_suggestions(self):
        rng = Random(974)
        spec = {"shots": [{"id": "a", "frames": 120}, {"id": "b", "frames": 60}],
                "assets": [{"id": "tone", "frames": 42}],
                "cues": [{"id": "fx", "kind": "sound", "shotId": "a", "assetId": "tone",
                          "start": 40, "rate": .7, "tail": 2},
                         {"id": "words", "kind": "caption", "shotId": "a", "start": 25, "duration": 80}],
                "motions": [{"id": "left", "subject": "rotor", "shotId": "a", "phase": 45, "speed": 3.25},
                            {"id": "right", "subject": "rotor", "shotId": "b", "phase": 75, "speed": 2}]}
        t = Timeline(spec, audit_mode="verify")
        for _ in range(300):
            cut = rng.randrange(10, 151)
            rate = rng.randrange(15, 201)
            start = rng.randrange(0, 71)
            change = {"a": {"frames": cut}, "fx": {"rate": rate / 100}, "words": {"start": start}}
            report = t.review(change)
            expected = set()
            if 42 * rate + 4200 > cut * rate:
                expected.add("end/fx")
            if start + 80 > cut:
                expected.add("end/words")
            if (45 * 4 + cut * 13 - 75 * 4) % (360 * 4):
                expected.add("phase/right")
            self.assertEqual({e["rule"] for e in report.get("effects", [])}, expected)
            if "alternative" in report:
                rows = t.rows | t.patch(report["alternative"]["changes"])
                self.assertEqual(rows["a"]["frames"], cut)
                self.assertEqual(rows["fx"]["rate"], rate / 100)
                self.assertEqual(rows["words"]["start"], start)
                self.assertLessEqual((rows["fx"]["start"] + 2) * rate + 4200, cut * rate)
                self.assertLessEqual(start + rows["words"]["duration"], cut)
                self.assertEqual((45 * 4 + 13 * cut - rows["right"]["phase"] * 4) % 1440, 0)
            elif expected:
                self.assertTrue(start >= cut or 2 * rate + 4200 > cut * rate)
