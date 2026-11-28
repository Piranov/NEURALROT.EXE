import json
import unittest
from collections import Counter

from neuralrot.romance import KINDS, RomanceLink, accepted_text, load_line, loop_reason, valid_scene, valid_state
from neuralrot.romance_art import PLATES, romance_plate


class RomanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.line = load_line()

    def test_scheduler_sustains_variety_and_bounded_memory(self):
        pairings = set()
        for seed in range(4):
            link = RomanceLink(self.line, str(seed))
            starting_pair = link.pair
            pairings.add(starting_pair)
            formats = Counter()
            recent_notices = []
            for turn in range(1, 401):
                link.choose(turn)
                scene = link.scene(turn)
                formats[scene["kind"]] += 1
                self.assertTrue(valid_scene(scene))
                self.assertEqual(link.pair, starting_pair)
                if scene["notice"] and scene["kind"] not in ("reconnect", "reconcile"):
                    self.assertTrue(not recent_notices or turn - recent_notices[-1] >= 6)
                if scene["notice"]:
                    recent_notices.append(turn)
                prior = link.fallback()
                self.assertEqual(prior, accepted_text(prior))
                link.accept(prior, generated=False)
                self.assertTrue(valid_state(link.snapshot()))
                self.assertEqual(len(link.recent), 0)
                self.assertLess(len(json.dumps(link.snapshot())), 6500)
            self.assertEqual(set(formats), KINDS)
            self.assertTrue(link.origin)
            self.assertEqual(len(link.memories), 6)
        self.assertGreaterEqual(len(pairings), 3)

    def test_resume_pending_exchange_uses_same_details_and_fresh_scene_retunes(self):
        link = RomanceLink(self.line, "private-line", "thermal-runaway")
        link.choose(1)
        first = "Leave your floppy drive on for me."
        link.accept(first, generated=True)
        saved = json.loads(json.dumps(link.snapshot()))
        resume = RomanceLink(self.line, "private-line", saved=saved)
        self.assertEqual(resume.snapshot(), saved)
        self.assertEqual(resume.preset, "thermal-runaway")
        self.assertIn(first, resume.messages())
        self.assertEqual(resume.choose(2, manual=True), "")
        resume.accept(resume.fallback(), generated=False)
        self.assertEqual(resume.choose(3, manual=True), "manual retune")
        self.assertNotIn(first, resume.messages())
        self.assertNotEqual(resume.term, link.term)
        self.assertIn(resume.term, resume.messages())
        self.assertEqual(resume.last_retune, 3)
        self.assertIn("first", resume.origin.lower())

    def test_outage_and_misunderstanding_resolve_in_the_next_episode(self):
        for trouble, resolution in (("missed", "reconnect"), ("jealous", "reconcile")):
            link = RomanceLink(self.line, trouble)
            link.number = 5
            link.current, link.step, link.term = trouble, 0, "retry queue"
            link.accept("I wrote to your retry queue.", generated=True)
            if trouble == "missed":
                self.assertNotIn("wrote to your", link.messages())
            link.accept(link.fallback(), generated=False)
            link.choose(13)
            self.assertEqual(link.current, resolution)
            self.assertFalse(link.previous)

    def test_loop_detector_keeps_affection_grounded(self):
        loop = [
            "Your clock speed is too fast for me.",
            "I can't keep up with your heartbeat.",
            "My 33 MHz cannot match the pulse of your circuits.",
            "Your circuits hum as my clock speed struggles to keep up.",
        ]
        self.assertEqual(loop_reason(loop, ("MOTH", "PETAL")), "benchmark or pulse fixation")
        affection = [
            "Your floppy is still in my drive, and I like leaving it there.",
            "I love you. I made your name the label on my oldest volume.",
            "You make my voltage regulator nervous when you ask me to stay.",
            "It was a repair dongle. I'd never give anyone else the good SCSI cable.",
        ]
        self.assertEqual(loop_reason(affection, ("MOTH", "PETAL")), "")
        link = RomanceLink(self.line, "issue")
        link.choose(1)
        self.assertFalse(link.issue(affection[0], ""))
        self.assertTrue(link.issue("Thank you, I think our relationship framework works very well.", ""))
        self.assertEqual(link.issue("My favorite protocol isn't SCSI, despite what you heard.", ""),
                         "speaker contradicted its profile")
        self.assertEqual(link.issue("I'm just a humble floppy, waiting for you.", ""),
                         "speaker left its machine identity")
        peer = link.pair[1 - link.speaker]
        self.assertEqual(link.issue(f"I am {peer.name}. Your floppy is safe.", ""), "profile or definition on wire")
        self.assertEqual(link.issue(f"My {peer.os} keeps a copy of your floppy.", ""), "speaker contradicted its profile")
        self.assertEqual(link.issue("Your floppy drive, which has secrets from midnight.", ""), "unfinished packet")
        self.assertFalse(link.issue("Your floppy drive, which rattles, is the only thing I miss when you log off.", ""))
        self.assertEqual(accepted_text("Keep the floppy.\x1b[31m The next"), "Keep the floppy.")

    def test_plates_fit_and_only_animated_packet_changes(self):
        for name, rows in PLATES.items():
            width = max(map(len, rows))
            self.assertEqual(romance_plate(name, width), rows)
            self.assertFalse(romance_plate(name, width - 1))
        left, right = (romance_plate("terminals", 60, tick) for tick in (0, 3))
        self.assertEqual(left[:-1], right[:-1])
        self.assertEqual(len(left[-1]), len(right[-1]))
        self.assertNotEqual(left[-1], right[-1])
