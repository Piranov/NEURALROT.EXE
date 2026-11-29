import fcntl
import json
import os
import pty
import random
import re
import select
import signal
import struct
import subprocess
import tempfile
import termios
import time
import unittest
from pathlib import Path

from neuralrot.display import cell_width, clip
from neuralrot.performances import cat_frame, encode_morse, equation_frame, morse_marks
from neuralrot.quest import Quest, fixation, quest_reply
from neuralrot.rot import assess
from neuralrot.settings import ROOT, load_settings, load_theme, theme_paths
from neuralrot.spectrum import BINS, ROWS, Spectrum, columns
from neuralrot.text import clean
from neuralrot.worlds import Adventure, Ledger, Romance, ToyShell

CLI = ROOT / "bin/neuralrot"
OFFLINE = ("meow", "cw-eternal", "equation-infinity", "spectrum-eternal")
PACK = OFFLINE + ("dungeon-1983", "quest-unhinged", "management-hell", "hot-plug", "irc-wars", "noob-hacker")


class WorldTests(unittest.TestCase):
    def test_dungeon_persists_the_gate_puzzle_between_turns(self):
        world = Adventure()
        for action in ("GO NORTH", "GO NORTH", "TAKE LANTERN", "GO EAST", "TALK FERRYMAN", "TAKE BRASS KEY"):
            world.action(action)
        self.assertEqual(world.room, "cistern")
        self.assertEqual(world.inventory, ["lantern", "brass key"])
        restored = Adventure()
        restored.restore(json.loads(json.dumps(world.snapshot())))
        restored.action("GO WEST")
        restored.action("UNLOCK DOOR")
        restored.action("GO NORTH")
        restored.action("TAKE SUNDIAL")
        self.assertEqual((restored.chapter, restored.room, restored.inventory), (2, "gate", []))
        self.assertIn("sundial", restored.result)
        self.assertIn("CHAPTER 2", restored.context("system").upper())
        for _ in range(20):
            restored.action("WAIT")
        self.assertEqual(restored.chapter, 3)

    def test_quest_detects_fixation_and_keeps_only_recent_continuity_on_retune(self):
        theme = load_theme("quest-unhinged")
        settings = load_settings(theme_defaults=theme.sampling, format="completion", history_pairs=16)
        quest = Quest(theme, settings, "seed", [])
        for turn in range(20):
            quest.accept({"role": "explorer", "text": f"FOLD THE TIDE {turn}"})
            quest.accept({"role": "system", "text": f"You find a second tide under plank {turn}."})
        self.assertEqual(len(quest.records), 8)
        self.assertEqual(fixation(quest.records), "repeated target")
        scenes = ["The chalk falls out of orbit.", "Every stair faces the chalk in orbit.",
                  "You watch the moon turn yellow.", "An orbit of chalk stains the sky."]
        self.assertEqual(fixation([{"role": "system", "text": line} for line in scenes]), "scene fixation")
        old = quest.messages("explorer", 41, 0, "")
        fresh = quest.messages("explorer", 41, 0, "repeated target")
        self.assertGreater(len(old), len(fresh))
        self.assertIn("Optional inspiration:", fresh[0]["content"])
        self.assertEqual(fresh[-1], old[-1])
        self.assertNotIn("plank 18", str(fresh))
        quest.accept({"role": "explorer", "text": "SIT INSIDE YELLOW", "reset_history": True})
        self.assertEqual(len(quest.records), 3)
        self.assertEqual(quest_reply("> Eat the concept of north.", "explorer", False, [], ""),
                         ("EAT THE CONCEPT OF NORTH", ""))
        self.assertTrue(quest_reply("EAT THE CONCEPT OF NORTH", "explorer", False,
                                    ["EAT THE CONCEPT OF NORTH"], "")[1])
        self.assertTrue(quest_reply("EAT THE CONCEPT OF", "explorer", True, [], "")[1])
        self.assertEqual(quest_reply('COMMAND 7 - "SWALLOW THE CORRIDOR." Then you are',
                                     "explorer", True, [], ""), ("SWALLOW THE CORRIDOR", ""))

    def test_toy_system_does_not_read_real_paths(self):
        world = ToyShell()
        world.record("explorer", "cat /etc/passwd", "")
        self.assertIn("file unavailable", world.result)
        world.record("explorer", "cd vault", "")
        world.record("explorer", "cat flag.txt", "")
        self.assertIn("FLAG{", world.result)
        self.assertEqual(world.found, ["flag.txt"])
        world.record("explorer", "ping example.com", "")
        self.assertIn("Imaginary target", world.result)

    def test_office_and_love_memories_are_bounded(self):
        office, love = Ledger(), Romance()
        for case in range(20):
            output = office.record("explorer", f"Audit file {case}", "")
            love.record("explorer", f"Remember {case} nanoseconds", "")
        self.assertEqual((office.ticket, len(office.tasks)), (20, 8))
        self.assertIn("HR CALENDAR", output)
        self.assertEqual(len(love.memories), 4)

    def test_rot_lets_expected_social_habits_advance(self):
        love = load_theme("hot-plug")
        dialogue = [f"Great work. I admire your {unit} {count} quantum copper switches."
                    for unit, count in zip(("cache", "buffer", "bus", "backplane", "resistor", "register"), range(10, 16))]
        reasons = assess(dialogue, ("NODE_01", "NODE_02"), 0.65, love.rot["ignore_social"])
        self.assertFalse(any(reason.startswith("social:") for reason in reasons))
        self.assertNotIn("repeated-structure", reasons)
        office = load_theme("management-hell")
        apologies = ["Sorry, I exported the spreadsheet as a knitted sleeve.",
                     "My fault, the deadline has been stapled to a goose.",
                     "I apologize, the projector will only accept soup.",
                     "Sorry, the fax prints the wrong person's annual review."]
        self.assertEqual(assess(apologies, ("DIR-004", "EMP-819"), 0.65, office.rot["ignore_social"]), ())


class ProceduralTests(unittest.TestCase):
    def test_all_21_themes_load(self):
        paths = theme_paths()
        self.assertEqual(len(list((ROOT / "themes").glob("*.toml"))), 21)
        self.assertTrue(set(PACK) <= paths.keys())
        for name in OFFLINE:
            self.assertNotEqual(load_theme(name).backend_policy, "required")

    def test_international_morse(self):
        self.assertEqual(encode_morse("SOS DE A9"), "... --- ...   -.. .   .- ----.")
        self.assertEqual(encode_morse("Å + ?"), ".-   .-.-.   ..--..")
        self.assertEqual(list(morse_marks(".- .   -")),
                         [(1, 1, 1), (2, 3, 3), (4, 1, 7), (8, 3, 0)])

    def test_feline_unicode_and_bounds(self):
        chunks = [cat_frame(random.Random(number), 5, number) for number in range(1, 50)]
        self.assertTrue(any("\n" in chunk for chunk in chunks))
        self.assertTrue(any(any(ord(char) > 0x7F for char in chunk) for chunk in chunks))
        self.assertLessEqual(max(map(len, chunks)), 1200)
        self.assertEqual(clip("😺にa", 4), "😺に")
        self.assertEqual(cell_width("🐈"), 2)

    def test_equation_generator_is_bounded_at_every_depth(self):
        for depth in range(1, 6):
            for number in range(1, 30):
                for mode in ("mixed", "coherent", "surreal"):
                    text = equation_frame(random.Random(number), number, mode, depth, 72)
                    self.assertLessEqual(max(map(len, text.splitlines())), 72)
                    self.assertLessEqual(len(text.splitlines()), 9)
                    self.assertEqual(text.count("("), text.count(")"))
                    self.assertTrue(re.search(r"[∫ℱ∑∏∂∞φ⎡′ᵢ]", text) or "i²" in text)
        settings = load_settings(equation_depth=5)
        self.assertEqual(settings.equation_depth, 5)

    def test_spectrum_is_continuous_bounded_and_resumable(self):
        receiver = Spectrum("fixture", "deep-space", 20, 0.35)
        old_carrier = receiver.signals[0]
        position = old_carrier.frequency
        for _ in range(9):
            receiver.advance()
        self.assertIs(receiver.signals[0], old_carrier)
        self.assertLess(abs(old_carrier.frequency - position), 0.01)
        for _ in range(100):
            receiver.advance()
        frame = receiver.frame()
        self.assertEqual(len(frame["waterfall"]), ROWS)
        self.assertEqual(len(frame["waterfall"][-1]), BINS)
        self.assertLessEqual(len(receiver.signals), 32)
        self.assertEqual(len(columns(frame["waterfall"][-1], 12)), 12)
        copy = Spectrum("another", "shortwave", 1, 0.35)
        copy.restore(json.loads(json.dumps(receiver.snapshot())), frame)
        receiver.advance()
        copy.advance()
        self.assertEqual(receiver.frame(), copy.frame())


class OfflineIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)
        self.settings = self.root / "settings.toml"
        self.settings.write_text("pause = 0\ntyping_ms = 0\nspectrum_fps = 24\n")
        self.env = dict(os.environ, PATH="/usr/bin:/bin", TERM="xterm-256color")

    def run_cli(self, state, *args):
        return subprocess.run([str(CLI), "--settings", str(self.settings), "--state-dir", str(state), *args],
                              cwd=ROOT, env=self.env, check=True, capture_output=True, text=True, timeout=8)

    def test_all_four_start_replay_and_resume_without_ollama_on_path(self):
        for name in OFFLINE:
            with self.subTest(name=name):
                state = self.root / name
                first = self.run_cli(state, "--theme", name, "--headless", "--turns", "1")
                replay = self.run_cli(state, "--replay", "latest", "--speed", "1000", "--headless")
                self.assertEqual(first.stdout, replay.stdout)
                self.run_cli(state, "--resume", "latest", "--headless", "--turns", "1")
                saved = [json.loads(path.read_text().splitlines()[-1]) for path in sorted(state.glob("*.jsonl"))]
                self.assertEqual([record["turn"] for record in saved], [1, 2])
                self.assertEqual([record["model"] for record in saved], ["procedural", "procedural"])
                if name == "cw-eternal":
                    self.assertRegex(first.stdout, r"^[.\- \n]+\Z")
                    debug = self.run_cli(state, "--replay", "latest", "--speed", "1000", "--headless", "--debug")
                    self.assertIn("[DECODE]", debug.stderr)
                elif name == "spectrum-eternal":
                    self.assertGreater(saved[-1]["world"]["number"], saved[0]["world"]["number"])

    def test_morse_resizes_and_restores_without_text_chrome(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        before = termios.tcgetattr(slave)
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 19, 83, 0, 0))
        proc = subprocess.Popen([str(CLI), "--theme", "cw-eternal", "--screensaver",
                                 "--state-dir", str(self.root / "tty")],
                                cwd=ROOT, env=self.env, stdin=slave, stdout=slave, stderr=slave)
        try:
            recorded = b""
            limit = time.monotonic() + 4
            while b"-.-." not in recorded and time.monotonic() < limit:
                if select.select([master], [], [], 0.1)[0]:
                    recorded += os.read(master, 8192)
            self.assertIn(b"-.-.", recorded)
            self.assertRegex(clean(recorded.decode(errors="ignore")), r"^[.\- \n]+\Z")
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 10, 25, 0, 0))
            proc.send_signal(signal.SIGWINCH)
            self.assertIsNone(proc.poll())
            os.write(master, b" ")
            self.assertEqual(proc.wait(timeout=5), 0)
            self.assertEqual(termios.tcgetattr(slave), before)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
