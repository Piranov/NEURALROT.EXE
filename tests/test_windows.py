import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from neuralrot.settings import ROOT, WINDOWS, load_settings
from neuralrot.transcript import Archive, new_id, open_segment


@unittest.skipUnless(WINDOWS, "requires native Windows")
class WindowsTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.directory = Path(self.folder.name)
        self.preset = self.directory / "test.toml"
        self.preset.write_text("pause = 0\ntyping_ms = 0\n", encoding="utf-8")

    def command(self, *args, check=True):
        state = self.directory / "archive"
        return subprocess.run(
            [sys.executable, "-m", "neuralrot", "--state-dir", str(state), "--settings", str(self.preset), *args],
            cwd=ROOT, check=check, capture_output=True, encoding="utf-8", timeout=15,
        )

    def test_theme_discovery_and_offline_replay(self):
        names = self.command("--list-themes").stdout
        self.assertIn("ฅ", names)
        self.assertIn("spectrum-eternal", names)
        first = self.command("--theme", "meow", "--headless", "--turns", "3")
        replay = self.command("--replay", "latest", "--speed", "1000", "--headless")
        self.assertEqual(first.stdout, replay.stdout)
        self.command("--resume", "latest", "--headless", "--turns", "1")
        data = sorted((self.directory / "archive").glob("*.jsonl"))
        numbers = [json.loads(line)["turn"] for part in data for line in part.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(numbers, [1, 2, 3, 4])

    def test_writer_lock_blocks_another_process_and_releases_on_exit(self):
        archive = Archive(self.directory / "archive", load_settings())
        with archive.writer():
            blocked = self.command("--theme", "meow", "--headless", "--turns", "1", check=False)
            self.assertEqual(blocked.returncode, 1)
            self.assertIn("another NEURALROT session", blocked.stderr)
        self.command("--theme", "meow", "--headless", "--turns", "1")

    def test_rotating_segment_stays_readable_during_replay(self):
        archive = Archive(self.directory, load_settings(max_segments=1))
        older, newer = new_id(), new_id()
        with archive.writer():
            archive.append({"id": older, "turn": 1, "text": "MEOW"})
            path = archive.segments(older)[0]
            with open_segment(path) as reading:
                archive.append({"id": newer, "turn": 1, "text": "PURR"})
                self.assertIn(b"MEOW", reading.read())
                archive.append({"id": newer, "turn": 2, "text": "MRRP"})
        self.assertEqual(len(archive.segments()), 1)
