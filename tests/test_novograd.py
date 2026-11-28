import json
import unittest

from neuralrot.novograd import IDENT, Director, broadcast_minute, load_station, valid_broadcast
from neuralrot.novograd_art import INK, artwork, catalog


class ScheduleTests(unittest.TestCase):
    def test_station_breaks_programme_mix_and_archive_remain_bounded(self):
        station = load_station()
        director = Director(station, "programme-check")
        used, kinds, breaks, signatures, completed = set(), set(), [], [], set()
        for turn in range(1, 1201):
            if insert := director.station_break(turn):
                kind, title, art, frequency, text = insert
                kinds.add(kind)
                breaks.append(turn)
                self.assertTrue(valid_broadcast({"kind": kind, "title": title, "art": art, "frequency": frequency,
                                                 "minute": broadcast_minute(turn), "ascii": station.ascii}))
                if text == IDENT:
                    signatures.append(turn)
                self.assertNotIn(text, director.readings)
                continue
            dispatch = director.dispatch(turn)
            self.assertNotIn(dispatch.program, director.programs)
            director.accept(dispatch, dispatch.brief, turn)
            used.add(dispatch.program)
            completed.update(director.story_done)
            self.assertLessEqual(len(director.active_stories), 2)
            self.assertLessEqual(len(director.readings), 8)
            self.assertLessEqual(len(json.dumps(director.snapshot())), 4800)
        self.assertEqual(signatures[0], 1)
        self.assertGreater(len(signatures), 10)
        self.assertTrue(all(station.ident_min <= next_ - current <= station.ident_max
                            for current, next_ in zip(breaks, breaks[1:])))
        self.assertGreaterEqual(len(used), 17)
        self.assertEqual(kinds, {"identity", "technical", "numbers", "archival"})
        self.assertEqual(completed, set(station.stories))

    def test_restore_preserves_story_and_next_station_ident(self):
        station = load_station()
        director = Director(station, "restore-check")
        director.station_break(1)
        for turn in range(2, 5):
            dispatch = director.dispatch(turn)
            director.accept(dispatch, dispatch.brief, turn)
        self.assertTrue(director.active_stories)
        state = json.loads(json.dumps(director.snapshot()))
        resumed = Director(station, director.session, [{"world": state, "turn": 4}])
        self.assertEqual(director.snapshot(), resumed.snapshot())
        self.assertEqual(director.dispatch(5), resumed.dispatch(5))
        self.assertEqual(director.station_break(director.identity_due), resumed.station_break(resumed.identity_due))

    def test_rot_rejects_editorial_paraphrases_and_allows_new_facts(self):
        director = Director(load_station(), "rot-check")
        previous = "Novograd Metalworks has awarded a medal to the steam whistle at the north gate."
        director.readings.append(previous)
        self.assertEqual(director.issue(previous, previous), "repeat bulletin")
        self.assertEqual(director.issue("Please note that all updates will adhere to the communication guidelines.",
                                        previous), "empty or editorial broadcast")
        self.assertEqual(director.issue("Three steam whistles are now missing from Novograd Metalworks.", previous), "")


class ArtworkTests(unittest.TestCase):
    def test_emblem_can_resize_and_has_editable_ascii_fallback(self):
        for width, height, lines in ((25, 5, 4), (42, 11, 9), (80, 20, 16)):
            with self.subTest(width=width):
                art = artwork("emblem", width, height, 0, ceremonial=True)
                self.assertEqual(len(art), lines)
                self.assertIn("НОВОГРАД", "".join(text for row in art for text, _ in row))
                self.assertTrue({"gold", "red", "steel"} <= {color for row in art for _, color in row})
                ascii_art = artwork("emblem", width, height, 0, ascii_only=True, ceremonial=True)
                result = "".join(text for row in ascii_art for text, _ in row)
                self.assertTrue(result.isascii())
                self.assertIn("NOVOGRAD", result)

    def test_static_and_animated_art_uses_station_inks(self):
        plates, _ = catalog()
        self.assertGreaterEqual(len(plates) - 2, 15)
        for name in plates:
            with self.subTest(name=name):
                rows = artwork(name, 80, 20, 0)
                self.assertTrue(rows)
                self.assertTrue(all(color in INK for row in rows for _, color in row))
        for name in ("vu", "scope", "testcard"):
            self.assertNotEqual(artwork(name, 80, 20, 0), artwork(name, 80, 20, 5))


if __name__ == "__main__":
    unittest.main()
