import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from neuralrot.paranoia import Conspiracy, load_network, valid_feed
from neuralrot.paranoia_art import DYNAMIC, INK, artwork, plates


class CaseTests(unittest.TestCase):
    def test_cases_escalate_rotate_revive_and_stay_bounded(self):
        for preset in ("suspicious", "paranoid", "total-meltdown"):
            with self.subTest(preset=preset):
                wire = Conspiracy(load_network(preset), "extended-check")
                voices, kinds, cases = set(), set(), set()
                depths = set()
                revivals = 0
                last_insert = 1
                for turn in range(1, 401):
                    wire.ensure_case(turn)
                    case = wire.case
                    cases.add(case.serial)
                    if interruption := wire.insert(turn):
                        kind, title, art, text = interruption
                        scene = case.scene(kind, title, "", art, wire.heat)
                        self.assertTrue(valid_feed(scene))
                        self.assertNotIn(text, wire.readings)
                        kinds.add(kind)
                        if turn > 1:
                            self.assertLessEqual(wire.cooldown[0], turn - last_insert)
                            self.assertLessEqual(turn - last_insert, wire.cooldown[1])
                        last_insert = turn
                        continue
                    reading = wire.reading(turn)
                    depths.add(reading.level)
                    voices.add(reading.voice)
                    wire.accept(reading, reading.wire_copy)
                    if case.return_to and case.level == 1:
                        revivals += 1
                    self.assertTrue(valid_feed(case.scene("reading", reading.title, reading.voice, reading.art, wire.heat)))
                    self.assertLessEqual(len(case.exhibits), 8)
                    self.assertLessEqual(len(wire.readings), 8)
                    self.assertLessEqual(len(wire.archive), 3)
                    self.assertLessEqual(len(json.dumps(wire.snapshot()).encode()), 16000)
                self.assertGreater(len(cases), 15)
                self.assertGreater(revivals, 0)
                self.assertEqual(depths, set(range(1, 9)))
                self.assertTrue({"host", "informant", "skeptic", "defector"} <= voices)
                self.assertEqual(kinds, {"banner", "intrusion", "board", "numbers", "calculation"})

    def test_retune_and_resume_preserve_the_case_and_change_the_brief(self):
        config = load_network()
        original = Conspiracy(config, "resume-check")
        original.ensure_case(1)
        original.insert(1)
        first = original.reading(2)
        recovery = original.reading(2, 1)
        self.assertNotEqual(first.source, recovery.source)
        self.assertIn("second source", recovery.fact)
        original.accept(recovery, recovery.wire_copy)
        restored = Conspiracy(config, original.session, [{"turn": 2, "world": json.loads(json.dumps(original.snapshot()))}])
        self.assertEqual(restored.snapshot(), original.snapshot())
        self.assertEqual(restored.reading(3), original.reading(3))

    def test_rot_rejects_troubleshooting_and_recycled_accusations(self):
        wire = Conspiracy(load_network(), "rot-check")
        wire.ensure_case(1)
        reading = wire.reading(2)
        self.assertEqual(wire.issue("Unplug the appliance and contact your technician for support.", reading),
                         "mundane or editorial reading")
        self.assertEqual(wire.issue("The exhibit was just filed at the Pentagon for a numbered review.", reading),
                         "reference outside the case")
        self.assertEqual(wire.issue("Prior exhibit: The labels were changed before the scheduled broadcast.", reading),
                         "internal brief leaked")
        self.assertEqual(wire.issue("Perhaps something happened, but possibly it was a perfectly normal event.", reading),
                         "disbelief without an accusation")
        wire.readings.append(reading.wire_copy)
        self.assertEqual(wire.issue(reading.wire_copy, reading), "repeated accusation")

    def test_user_configuration_merges_pools_and_can_set_intensity(self):
        with tempfile.TemporaryDirectory() as scratch:
            directory = Path(scratch)
            path = directory / "paranoia.toml"
            path.write_text('[network]\nintensity="suspicious"\n[pools]\nobjects=["pens","cups","rugs","fuses"]\n')
            with patch("neuralrot.paranoia.CONFIG_DIR", directory):
                config = load_network()
                self.assertEqual(config.intensity, "suspicious")
                self.assertEqual(config.pools["objects"], ["pens", "cups", "rugs", "fuses"])
                self.assertGreater(len(config.pools["evidence"]), 20)
                self.assertEqual(load_network("total-meltdown").intensity, "total-meltdown")


class VisualTests(unittest.TestCase):
    def setUp(self):
        wire = Conspiracy(load_network(), "visual-check")
        wire.ensure_case(1)
        self.scene = wire.case.scene("board", "NEW EVIDENCE ADDED", "", "board", wire.heat)

    def test_art_catalog_and_dynamic_plates(self):
        self.assertGreaterEqual(len(plates()) + len(DYNAMIC), 20)
        for kind in (*plates(), *DYNAMIC):
            with self.subTest(kind=kind):
                rows = artwork(kind, self.scene, 94)
                self.assertTrue(rows)
                self.assertTrue(all(ink in INK and part.isascii() for row in rows for part, ink in row))
        self.assertNotEqual(artwork("interference", self.scene, 60, 0), artwork("interference", self.scene, 60, 2))

    def test_case_board_keeps_links_in_wide_and_narrow_panels(self):
        for width in (18, 34, 44, 80):
            with self.subTest(width=width):
                rows = artwork("board", self.scene, width)
                self.assertTrue(all(sum(len(part) for part, _ in row) <= width for row in rows))
                red = "".join(part for row in rows for part, ink in row if ink == "red")
                self.assertIn("|", red)
                self.assertIn(str(self.scene["year"]), "".join(part for row in rows for part, _ in row))


if __name__ == "__main__":
    unittest.main()
