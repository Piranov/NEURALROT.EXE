import fcntl
import json
import os
import pty
import random
import select
import signal
import struct
import subprocess
import tempfile
import termios
import threading
import time
import unittest
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

from neuralrot.backend import Ollama
from neuralrot.display import Terminal, clip, wrap
from neuralrot.engine import Dialogue, degenerate
from neuralrot.settings import ROOT, load_settings, load_theme
from neuralrot.text import clean, complete_sentences, text_art
from neuralrot.transcript import Archive, new_id

CLI = ROOT / "bin/neuralrot"


class CoreTests(unittest.TestCase):
    def test_artpack_recognizes_source_and_the_stock_cat_face(self):
        from neuralrot.artpack import cat_motif, source_lines

        for source in (
            'print("  ╱╲")',
            'image = "___" + "▒▒"',
            'from pathlib import Path\ndef draw():\n    print("▒")',
            'art = r"""\n   ╱╲\n  ╱霧╲\n  ░░░░\n"""',
            'const image = ["+", "-"];\nconsole.log(image.join(""));',
            'print("  -- " +\n      "  >霧<" +\n      "  ▒▒")',
            '<figure>\n  <img src="artifact.svg">\n</figure>',
        ):
            with self.subTest(source=source):
                self.assertEqual(source_lines(source), len(source.splitlines()))
        for artifact in (
            'x = 2 + ∞\nERROR: waveform ate its own ∑',
            '[IF ▒ THEN MOON]\n「霧」\n  ╱╲ ',
            'banner = "YOU ARE STILL FOG"\n▒▒░░',
            '\\╳//\n  (;;)',
        ):
            with self.subTest(artifact=artifact):
                self.assertEqual(source_lines(artifact), 0)
        self.assertEqual(source_lines('  ┌──────\n  │ 霧\n  │░░\nprint("error")'), 1)
        mixed_c = " |_/|\n /___|\n*/\n#include <iostream>\nusing namespace std;\nint a[500];\nint i = 2, j = 2;"
        self.assertEqual(source_lines(mixed_c), 4)
        for cat in ('  /_/\\\n ( o.o )\n > ^ <', 'caption\n ╱╲_╱╲\n\n| ◉ ω ◉ |  WORD',
                    '  /\\    /\\ hello\n  ( O_O )', ' /\\_/\\ \n / o O o \\ \n | ^__^ |', ' =^.^= '):
            self.assertTrue(cat_motif(cat), cat)
        self.assertFalse(cat_motif('   /\\\n  ( O )\n   ╲╱'))

    def test_artpack_viewport_follows_last_glyph_across_blank_rows_and_widths(self):
        artwork = "  界─\n     ! " + "\n" * 25
        view = SimpleNamespace(debug=False, active=True, visible=artwork, wanted=artwork,
                               count=2, entries=[], colors=[0], artpack_colors=[], session="test", observe=True)
        for width in (5, 32):
            painted = []
            Terminal.draw_artpack(view, lambda y, x, row, color: painted.append((y, x, row)), 5, width)
            self.assertTrue(any("!" in row for _, _, row in painted))
            self.assertTrue(all(0 <= x < width - 1 for _, x, _ in painted))

    def test_artpack_context_modes_stay_short_and_repetition_resets(self):
        from neuralrot.artpack import repetition, request

        theme = load_theme("brainrot-maximum")
        recent = ["++ gasometer", "  ╱╲  feather", "   ┌──┐\n~~~ gelatin"]
        rng = random.Random(21)
        modes = {}
        for _ in range(100):
            mode, prompt = request(theme, recent, rng)
            modes.setdefault(mode, []).append(prompt)
        self.assertGreater(len(modes["spontaneous"]), 65)
        self.assertTrue(all("gelatin" not in prompt for prompt in modes["spontaneous"]))
        self.assertIn(recent[-1], modes["continuation"][0])
        self.assertTrue(all("feather" not in prompt for prompt in modes["collision"]))
        self.assertEqual(request(theme, recent, rng, chain=2)[0], "spontaneous")
        self.assertEqual(repetition(recent, 0.65), "")
        boxes = [f"┌──────┐\n│ {word} │\n└──────┘" for word in ("mica", "asphalt", "reeds", "brine")]
        self.assertEqual(repetition(boxes, 0.65), "repeated visual structure")
        self.assertEqual(repetition([" ╳░╳"] * 4, 0.65), "repeated artifact or caption")
        repeated = [f"  /=\\ \n( o.o )\n > ^ <\n{word}" for word in ("snow", "moss", "plastic")]
        self.assertEqual(repetition([*repeated[:2], *recent, repeated[-1]], 0.65),
                         "repeated visual structure")

    def test_sentence_boundaries_allow_prices_abbreviations_and_closing_quotes(self):
        self.assertEqual(complete_sentences("Next: Dr. Echo at 9 a.m. in aisle three"), "")
        self.assertEqual(complete_sentences('The sign reads "Only $19.96!" The sign also'),
                         'The sign reads "Only $19.96!"')
        self.assertEqual(complete_sentences("One last chord. Only $19.", streaming=True), "One last chord.")
        self.assertEqual(complete_sentences("No. I said"), "No.")
        self.assertEqual(complete_sentences("File No. 9 is in"), "")
        self.assertEqual(complete_sentences("File No. ", streaming=True), "")

    def test_sanitizes_split_ansi_and_control_families(self):
        self.assertEqual(clean("A\x1b["), "A")
        self.assertEqual(clean("A\x1b[31mB\x1b]2;TITLE\x07C\x1bPpayload\x1b\\D"
                               "\x9b2J\x9dsecret\x9cE\u202e\0\x7f\r\n"), "ABCDE\n")
        self.assertEqual(clean("░▒▓█ 例\n  > list"), "░▒▓█ 例\n  > list")

    def test_fictional_seals_mask_official_signatures(self):
        from neuralrot.text import seal_signatures

        record = "Signed by Prime Minister Von Orr, on behalf of the Ministry of Roofs. Mr. A"
        self.assertEqual(seal_signatures(record),
                         "Signed by Prime Minister [SEALED], on behalf of the Ministry of Roofs. Mr. [SEALED]")

    def test_wrapping_uses_cells_and_keeps_blank_lines(self):
        self.assertEqual(clip("A界Z", 3), "A界")
        self.assertEqual(list(wrap("ABCD\n\n  ┌──┐", 4)), ["ABCD", "", "  ┌─", "─┐"])
        self.assertEqual(list(wrap("A 界Z  \n\n  ┌──┐", 4, words=False)),
                         ["A 界", "Z  ", "", "  ┌─", "─┐"])

    def test_artwork_fences_and_hard_caps_preserve_completed_rows(self):
        rows = "  ┌─┐ \n  │界\n  └─┘  \n"
        self.assertEqual(text_art(f"```text\n{rows}\n```\nCommentary", limited=True), rows)
        self.assertEqual(text_art(rows, limited=False), rows)
        self.assertEqual(text_art(rows + "\n[unfinished", limited=True), rows[:-1])
        self.assertEqual(text_art("```\n" + rows, limited=True), "")
        self.assertEqual(text_art("  │ unfin", limited=True), "")
        self.assertEqual(text_art("```\n   /╲   This meme is a creative take on that.\n```", limited=False),
                         "   /╲")

    def test_repetition(self):
        self.assertEqual(degenerate("", [], ""), "empty transmission")
        self.assertEqual(degenerate("  RE: Open! ", ["re open"], ""), "echo detected")
        self.assertEqual(degenerate("see node 13 " * 12, [], ""), "loop detected")
        prior = [f"READ K-92/SERVICE BULLETIN / COPY {n}" for n in range(1, 4)]
        self.assertEqual(degenerate("READ K-92/SERVICE BULLETIN / COPY 4", prior, ""), "numbered loop detected")
        self.assertEqual(degenerate("zzzzzzzzzzzzzzzzzzzz", [], ""), "stuck symbol")
        self.assertEqual(degenerate("Let's begin. How I can assist? Let me know how I can help.", [], ""), "lost framing")
        self.assertEqual(degenerate("The return spool is under ice.", [], "open spool"), "")

    def test_dialogue_is_independent_and_bounded(self):
        dialogue = Dialogue(load_theme("phosphor"), load_settings(format="completion", history_pairs=2, history_chars=800))
        for index in range(50):
            messages = dialogue.messages("")
            self.assertEqual(messages[-1]["content"], dialogue.last)
            prompt = dialogue.theme.explorer_prompt if index % 2 == 0 else dialogue.theme.system_prompt
            self.assertEqual(messages[0]["content"], prompt)
            replies = [item["content"] for item in messages if item["role"] == "assistant"]
            for reply in replies:
                self.assertTrue(reply.startswith(dialogue.role) or reply == dialogue.theme.explorer_example[1]
                                or reply == dialogue.theme.system_example[1])
            dialogue.accept({"role": dialogue.role, "input": messages[-1]["content"],
                             "text": f"{dialogue.role} packet {index}", "turn": index + 1, "elapsed": index})
        self.assertEqual([len(items) for items in dialogue.history.values()], [2, 2])
        self.assertEqual([len(items) for items in dialogue.recent.values()], [6, 6])
        dialogue.accept({"role": "explorer", "input": "ping", "text": "explorer relay 51",
                         "turn": 51, "elapsed": 50, "reset_history": True})
        self.assertEqual(list(dialogue.history["explorer"]), [("ping", "explorer relay 51")])

    def test_settings_and_local_endpoint(self):
        with self.assertRaises(ValueError):
            load_settings(threads=0)
        with self.assertRaises(ValueError):
            load_settings(temperature=float("nan"))
        for remote in ("http://example.com", "https://localhost", "http://localhost/api", "http://127.0.0.1@abc"):
            with self.assertRaises(ValueError):
                Ollama.parse_endpoint(remote)
        self.assertEqual(Ollama.parse_endpoint("http://[::1]:11434"), ("::1", 11434))


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(self.sandbox.cleanup)
        self.directory = Path(self.sandbox.name)
        self.session = new_id()
        self.theme = load_theme("phosphor").snapshot()
        self.settings = load_settings(segment_kib=64, storage_mib=1, max_segments=2)

    def record(self, count, session=None):
        return {"version": 1, "turn": count, "id": session or self.session, "role": "system",
                "model": "model", "text": "零" * 2000, "input": "", "cue": "",
                "started": count - 1, "elapsed": count, "theme": self.theme}

    def test_rotation_global_cap_and_concurrent_writer(self):
        archive = Archive(self.directory, self.settings)
        with archive.writer():
            with self.assertRaisesRegex(ValueError, "already generating"):
                with Archive(self.directory, self.settings).writer():
                    self.fail("second writer")
            for number in range(1, 41):
                archive.append(self.record(number))
            all_parts = archive.segments()
            self.assertEqual(len(all_parts), 2)
            self.assertTrue(all(path.stat().st_size <= 65536 for path in all_parts))
            other = new_id()
            archive.append(self.record(1, other))
            self.assertEqual(len(archive.segments()), 2)
        turns = [record["turn"] for record in archive.records(self.session)]
        self.assertGreater(turns[0], 1)
        self.assertEqual(turns[-1], 40)
        self.assertEqual(archive.summaries()[0], other)

    def test_repairs_partial_record_and_skips_corruption(self):
        archive = Archive(self.directory, self.settings)
        with archive.writer():
            archive.append(self.record(1))
            with archive.segments()[0].open("ab") as handle:
                handle.write(b'{"incomplete":')
            archive.append(self.record(2))
            with archive.segments()[0].open("ab") as handle:
                handle.write(b'{"bad":"event"}\n{"incomplete":')
        self.assertEqual([item["turn"] for item in archive.records(self.session)], [1, 2])

    def test_storage_byte_budget_rotates_across_sessions(self):
        archive = Archive(self.directory, replace(self.settings, max_segments=128))
        with archive.writer():
            for number in range(1, 401):
                archive.append(self.record(number, self.session if number <= 100 else "20270101T000000Z-000abc"))
            self.assertLessEqual(sum(path.stat().st_size for path in archive.segments()), 1024 * 1024)
            self.assertEqual(list(archive.records(self.session)), [])


class FixtureHandler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.payloads.append(payload)
        item = self.server.responses.pop(0) if self.server.responses else ["Spool mounted. Sector 9 awaits."]
        if callable(item):
            item = item(payload)
        if item is None:
            self.send_error(503)
            return
        if isinstance(item, tuple):
            item, metrics = item
        else:
            metrics = {}
        self.send_response(200)
        self.end_headers()
        try:
            for line in item:
                event = {"response": line} if self.path == "/api/generate" else {"message": {"content": line}}
                self.wfile.write(json.dumps(event | {"done": False}).encode() + b"\n")
                self.wfile.flush()
                time.sleep(0.02)
            done = {"done": True, "prompt_eval_count": 42, "eval_count": 9} | metrics
            self.wfile.write(json.dumps(done).encode() + b"\n")
        except (BrokenPipeError, ConnectionResetError):
            pass


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(self.sandbox.cleanup)
        self.directory = Path(self.sandbox.name)
        try:
            self.server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
        except PermissionError:
            self.skipTest("loopback networking is unavailable")
        self.server.responses = []
        self.server.payloads = []
        self.addCleanup(self.server.server_close)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        config = self.directory / "config.toml"
        config.write_text(f'endpoint = "http://127.0.0.1:{self.server.server_port}"\n'
                          'pause = 0\nduty_cycle = 1\ntyping_ms = 0\nformat = "chat"\n')
        self.command = [str(CLI), "--settings", str(config), "--state-dir", str(self.directory)]

    def cli(self, *args):
        return subprocess.run([*self.command, *args], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True, timeout=15, check=True)

    def test_recovery_resume_and_replay(self):
        self.server.responses.extend([None, [], ["READ SPOOL"], ["Sector 34 aboard.\x1b[", "31m Try FILE-6."],
                                      ["OPEN FILE-6"]])
        first = self.cli("--headless", "--debug", "--turns", "2")
        self.assertIn("CARRIER LOST", first.stderr)
        self.assertIn("EMPTY TRANSMISSION", first.stderr)
        self.assertIn("prompt=42 output=9", first.stderr)
        self.assertIn("Sector 34 aboard. Try FILE-6.", first.stdout)
        self.assertNotIn("\x1b", first.stdout)
        final = self.cli("--headless", "--resume", "latest", "--turns", "1")
        self.assertIn("[000003 REED/09]", final.stdout)
        self.assertTrue(self.server.payloads[-1]["messages"][-1]["content"].startswith("Sector 34 aboard. Try FILE-6."))
        self.assertEqual(self.server.payloads[-1]["options"]["num_gpu"], 0)
        self.assertEqual(self.server.payloads[-1]["options"]["num_thread"], 2)
        received = len(self.server.payloads)
        replay = self.cli("--headless", "--replay", "latest", "--speed", "100")
        self.assertIn("[000001 REED/09]", replay.stdout)
        self.assertIn("[000003 REED/09]", replay.stdout)
        self.assertEqual(len(self.server.payloads), received)

    def test_brainrot_discards_refusals_and_prompt_echoes(self):
        theme = load_theme("brainrot-maximum")
        self.server.responses.extend([
            ["I'm sorry, but I can't proceed with the request as it violates community ", "guidelines."],
            [theme.system_prompt],
            (["```\n   incomplete\n    \\"], {"done_reason": "length"}),
            ([""], {"done_reason": "stop"}),
            (["```text\n  (°ロ°)\x1b[", "31m \n\n    界━━\n\n```\nAn explanation"],
             {"done_reason": "stop", "eval_count": 224}),
            ["  ~~~zzzzz~~~~\n   /╲"],
        ])
        run = self.cli("--theme", theme.id, "--headless", "--turns", "2")
        records = [json.loads(line) for line in next(self.directory.glob("*.jsonl")).read_text().splitlines()]
        self.assertEqual(records[0]["diagnostics"], {"assistant reply": 1, "prompt echo": 1,
                         "empty artwork": 1, "truncated artwork": 1, "generation mode": "spontaneous",
                         "raw completion": False})
        self.assertEqual(records[0]["text"], "  (°ロ°) \n\n    界━━\n")
        self.assertEqual(records[1]["text"], "  ~~~zzzzz~~~~\n   /╲")
        self.assertTrue(all(len(payload["messages"]) == 1 for payload in self.server.payloads))
        self.assertEqual(run.stdout, "".join(record["text"] + "\n\n" for record in records))
        replay = self.cli("--headless", "--replay", "latest", "--speed", "100")
        self.assertEqual(replay.stdout, run.stdout)
        self.assertEqual(run.stderr, "")

    def test_brainrot_raw_uses_a_fragment_prompt_and_resumes_its_tape(self):
        config = self.directory / "config.toml"
        config.write_text(config.read_text().replace('format = "chat"', 'format = "completion"'))
        appearance = "  ──霧\n  │○"
        self.server.responses.extend([[appearance], [" §\n  ~~"]])
        self.cli("--theme", "brainrot-maximum", "--headless", "--turns", "1")
        self.cli("--resume", "latest", "--headless", "--turns", "1")
        for payload in self.server.payloads:
            self.assertTrue(payload["raw"])
            self.assertTrue(payload["prompt"].startswith("ASCII art\n\n"))
            self.assertNotIn("=== I/O LOG ===", payload["prompt"])
        archive = Archive(self.directory, load_settings())
        records = list(archive.records(archive.summaries()[0]))
        self.assertEqual([record["turn"] for record in records], [1, 2])
        self.assertEqual(records[0]["text"], appearance)
        self.assertTrue(records[0]["diagnostics"]["raw completion"])

    def test_brainrot_retries_source_and_steers_around_frequent_cats(self):
        from neuralrot.artpack import FORM_SHAPES

        cat = " /_/\\\n( o.o )\n > ^ <"
        new_cat = "a caption\n  /\\_/\\\n ( 0_0 )\n   =v="
        other_art = ("    >÷<\n ░▒░", "∫\n   +∞", " ~~\n:::::", "   μ\n╱╳╲", "   ╱△")
        source = 'print("a picture would go here")'
        self.server.responses.extend([[source], [cat], [other_art[0]], [new_cat], [cat], [new_cat],
                                      *([text] for text in other_art[1:]), [cat]])
        run = self.cli("--theme", "brainrot-maximum", "--headless", "--turns", "9")
        archive = Archive(self.directory, load_settings())
        records = list(archive.records(archive.summaries()[0]))
        self.assertEqual(records[0]["diagnostics"]["source code"], 1)
        self.assertEqual(records[3]["diagnostics"]["context reset"], "repeated cat motif")
        self.assertEqual(records[3]["diagnostics"]["cat motif cooldown"], 1)
        for record in records[3:7]:
            self.assertEqual(record["diagnostics"]["generation mode"], "spontaneous")
            self.assertTrue(record["input"].endswith(FORM_SHAPES))
            self.assertNotIn("cat", record["input"])
        self.assertEqual(records[8]["text"], cat)
        self.assertNotIn("cat motif cooldown remaining", records[7]["diagnostics"])
        self.assertNotIn(source, run.stdout)
        self.assertEqual(run.stdout.count(cat + "\n\n"), 2)
        self.assertEqual(len(self.server.payloads), 11)

    def test_brainrot_reports_a_model_stuck_in_source_code(self):
        from neuralrot.artpack import SOURCE_RETRY_LIMIT

        self.server.responses.extend([['print("ASCII")']] * SOURCE_RETRY_LIMIT)
        run = subprocess.run([*self.command, "--theme", "brainrot-maximum", "--headless", "--turns", "1"],
                             capture_output=True, text=True, timeout=15)
        self.assertEqual(run.returncode, 1)
        self.assertEqual(run.stdout, "")
        self.assertIn("repeatedly returned source code", run.stderr)
        self.assertEqual(len(self.server.payloads), SOURCE_RETRY_LIMIT)

    def test_legacy_brainrot_tape_replays_and_resume_opens_an_artpack(self):
        from neuralrot.performances import local_record

        old = replace(load_theme("brainrot-maximum"), presentation="fragments", performance="dialogue")
        session = new_id()
        archive = Archive(self.directory, load_settings())
        with archive.writer():
            archive.append(local_record(old, session, 1, "old fragments", 0, 0))
        self.assertIn("old fragments", self.cli("--headless", "--replay", session, "--speed", "100").stdout)
        self.assertEqual(self.server.payloads, [])
        self.server.responses.append(["  ┌──┐\n  └░═"])
        self.cli("--headless", "--resume", session, "--turns", "1")
        sessions = [name for name in archive.summaries() if name != session]
        self.assertEqual(len(sessions), 1)
        record = next(archive.records(sessions[0]))
        self.assertEqual((record["turn"], record["theme"]["performance"]), (1, "artpack"))

    def test_vapor_retries_cutoff_and_only_shares_complete_sentences(self):
        self.server.responses.extend([
            (["Someone left a receipt next to the"], {"done_reason": "length"}),
            (["The PA plays one last chord.", " A second chord begins before"], {"eval_count": 65}),
            (["LOST PROPERTY / rehearsal cassette"], {"done_reason": "stop", "eval_count": 106}),
        ])
        run = self.cli("--theme", "vapor-199x", "--headless", "--turns", "2")
        records = [json.loads(line) for line in next(self.directory.glob("*.jsonl")).read_text().splitlines()]
        self.assertEqual(records[0]["text"], "The PA plays one last chord.")
        self.assertEqual(records[0]["diagnostics"], {"truncated sentence": 1, "trimmed cutoff": 1})
        self.assertIn("The PA plays one last chord.", self.server.payloads[-1]["messages"][-1]["content"])
        self.assertNotIn("A second chord", records[1]["input"])
        self.assertNotIn("A second chord", run.stdout)
        self.assertEqual(records[1]["text"], "LOST PROPERTY / rehearsal cassette")

    def test_liminal_trims_cutoff_but_keeps_a_finished_floor_plan(self):
        self.server.responses.extend([
            (["C-4: The carpet ends at a pool. Under the diving board"], {"done_reason": "length"}),
            (["[C-4]---[POOL]\n  |\n[LOCKERS]"], {"done_reason": "stop"}),
        ])
        self.cli("--theme", "liminal", "--headless", "--turns", "2")
        records = [json.loads(line) for line in next(self.directory.glob("*.jsonl")).read_text().splitlines()]
        self.assertEqual(records[0]["text"], "C-4: The carpet ends at a pool.")
        self.assertNotIn("Under the diving board", records[1]["input"])
        self.assertEqual(records[1]["text"], "[C-4]---[POOL]\n  |\n[LOCKERS]")

    def test_radio_ministry_retunes_and_replays_without_requiring_the_backend(self):
        from neuralrot.novograd import IDENT

        def read_wire(payload):
            brief = payload["messages"][-1]["content"].split("Dispatch: ", 1)[-1]
            return [brief]

        self.server.responses.extend([["Please note that all updates will adhere to communication guidelines."],
                                      read_wire, read_wire])
        live = self.cli("--theme", "radio-ministry", "--headless", "--turns", "2")
        self.assertIn(f"06:00 — STATION IDENTIFICATION\n{IDENT}", live.stdout)
        self.assertEqual(len(self.server.payloads), 2)
        first, second = [payload["messages"][-1]["content"] for payload in self.server.payloads]
        self.assertNotEqual(first.splitlines()[0], second.splitlines()[0])
        self.assertIn("empty or editorial broadcast", self.cli("--diagnostics", "latest").stdout)
        resumed = self.cli("--resume", "latest", "--headless", "--turns", "1")
        self.assertIn("06:10 — ", resumed.stdout)
        self.assertNotIn(IDENT, resumed.stdout)
        replay = self.cli("--replay", "latest", "--headless", "--speed", "100")
        self.assertEqual(replay.stdout, live.stdout + resumed.stdout)
        self.assertEqual(len(self.server.payloads), 3)
        self.assertNotIn("COPY DESK", replay.stdout)

    def test_legacy_radio_tape_replays_with_its_original_headings(self):
        from neuralrot.performances import local_record
        from neuralrot.settings import load_settings
        from neuralrot.transcript import Archive, new_id

        theme = replace(load_theme("radio-ministry"), performance="dialogue",
                        presentation="state-radio", system="COPY DESK")
        session = new_id()
        archive = Archive(self.directory, load_settings())
        with archive.writer():
            archive.append(local_record(theme, session, 1, "Directive 42. Rain is suspended.", 0, 0))
        result = self.cli("--replay", session, "--headless", "--speed", "100")
        self.assertIn("★ FILE DS-00001 / CORRECTION / COPY DESK", result.stdout)
        self.assertEqual(self.server.payloads, [])

    def test_novograd_screensaver_resizes_and_restores_terminal(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        before = termios.tcgetattr(slave)
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 31, 106, 0, 0))
        process = subprocess.Popen([*self.command, "--theme", "radio-ministry", "--screensaver"],
                                   stdin=slave, stdout=slave, stderr=slave, env=dict(os.environ, TERM="xterm-256color"))
        self.addCleanup(self.stop_process, process)
        self.read_until(master, b"MAY NOVOGRAD PROSPER")
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 13, 35, 0, 0))
        process.send_signal(signal.SIGWINCH)
        self.read_until(master, b"RADIO NOVOGRAD")
        os.write(master, b" ")
        self.assertEqual(process.wait(timeout=5), 0)
        self.assertEqual(termios.tcgetattr(slave), before)

    def test_paranoia_retries_with_a_new_exhibit_and_replays_without_model_calls(self):
        def read_exhibit(payload):
            exhibit = payload["messages"][-1]["content"].splitlines()[0]
            return [exhibit.split("): ", 1)[-1]]

        self.server.responses.extend([["Unplug your refrigerator and contact your technician for more advice."],
                                      read_exhibit, read_exhibit])
        live = self.cli("--theme", "paranoia-net", "--intensity", "total-meltdown", "--headless", "--turns", "2")
        self.assertIn("THE TRUTH IS LEAKING.", live.stdout)
        self.assertIn("[C-0001/1]", live.stdout)
        first, second = [payload["messages"][-1]["content"] for payload in self.server.payloads]
        self.assertNotEqual(first, second)
        self.assertIn("second source", second)
        self.assertIn("mundane or editorial reading", self.cli("--diagnostics", "latest").stdout)
        resumed = self.cli("--resume", "latest", "--intensity", "total-meltdown", "--headless", "--turns", "1")
        self.assertIn("[C-0001/2]", resumed.stdout)
        tape = self.cli("--replay", "latest", "--headless", "--speed", "100")
        self.assertEqual(tape.stdout, live.stdout + resumed.stdout)
        self.assertEqual(len(self.server.payloads), 3)

    def test_paranoia_screensaver_resizes_and_restores_terminal(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        before = termios.tcgetattr(slave)
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 29, 100, 0, 0))
        process = subprocess.Popen([*self.command, "--theme", "paranoia-net", "--screensaver"],
                                   stdin=slave, stdout=slave, stderr=slave, env=dict(os.environ, TERM="xterm-256color"))
        self.addCleanup(self.stop_process, process)
        self.read_until(master, b"UNAUTHORIZED BROADCAST")
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 12, 34, 0, 0))
        process.send_signal(signal.SIGWINCH)
        self.read_until(master, b"PRIVATE MIRROR 07")
        os.write(master, b" ")
        self.assertEqual(process.wait(timeout=5), 0)
        self.assertEqual(termios.tcgetattr(slave), before)

    def test_legacy_paranoia_tape_keeps_document_presentation(self):
        from neuralrot.performances import local_record

        theme = replace(load_theme("paranoia-net"), performance="dialogue",
                        presentation="document", system="CLOCKFORK")
        session = new_id()
        archive = Archive(self.directory, load_settings())
        with archive.writer():
            archive.append(local_record(theme, session, 1, "The original count has been sealed.", 0, 0))
        replay = self.cli("--replay", session, "--headless", "--speed", "100")
        self.assertIn("FILE 0001    CLOCKFORK    [RESTRICTED]", replay.stdout)
        self.assertEqual(self.server.payloads, [])

    def dungeon_checkpoint(self, *commands):
        from neuralrot.dungeon import Dungeon
        from neuralrot.performances import local_record

        session = new_id()
        game = Dungeon(session)
        game.seed = 0
        game.restart(1)
        text = game.opening()
        for command in commands:
            text = game.resolve(command).text
        theme = load_theme("dungeon-1983")
        record = local_record(theme, session, 1, text, 0, 0)
        record.update(model="qwen2.5:1.5b", dungeon=game.context_status(), world=game.snapshot())
        archive = Archive(self.directory, load_settings())
        with archive.writer():
            archive.append(record)
        return session, game

    def test_dungeon_rejects_contradictions_and_preserves_command_boundaries(self):
        session, game = self.dungeon_checkpoint()
        self.server.responses.extend([
            (["GO ", "NORTH"], {"done_reason": "length"}),
            (["You cross the locked door and take a lantern.", " After a long"], {"done_reason": "length"}),
            ["TAKE LANTERN"],
            ["GO UP"],
            ["GO NORTH"],
            ["GO EAST"],
            (["You hear a faint, ", "uneven tick.", " Something else"], {"done_reason": "length"}),
            ["GO NORTH"],
        ])
        run = self.cli("--resume", session, "--headless", "--turns", "6")
        records = list(Archive(self.directory, load_settings()).records(session))
        self.assertIn("> GO NORTH", records[1]["text"])
        self.assertEqual(records[1]["world"]["room"], "yard")
        self.assertNotIn("cross the locked door", run.stdout)
        self.assertNotIn("After a long", run.stdout)
        self.assertIn("> TAKE LANTERN\n\nYou don't see that here.", run.stdout)
        self.assertIn("> GO UP\n\nYou can't go that way.", run.stdout)
        self.assertIn("You hear a faint, uneven tick.", run.stdout)
        self.assertNotIn("Something else", run.stdout)
        self.assertIn("> GO NORTH\n\nThe iron door is locked.", run.stdout)
        self.assertEqual(records[-1]["world"]["room"], "gallery")
        self.assertEqual(records[-1]["world"]["objects"], game.objects)
        self.assertTrue(all(not record.get("artifact") and not record["cue"] for record in records))
        self.assertNotIn("WORLD EVENT", run.stdout)
        self.assertNotIn("ROT ENGINE", run.stdout)
        calls = len(self.server.payloads)
        replay = self.cli("--replay", session, "--headless", "--speed", "100")
        self.assertTrue(replay.stdout.endswith(run.stdout))
        self.assertEqual(len(self.server.payloads), calls)

    def test_quest_passes_impossible_actions_and_only_accepted_prose(self):
        self.server.responses.extend([
            (["You stand inside a lake's shadow. To the left"], {"done_reason": "length"}),
            (["> Eat the concept of north."], {"done_reason": "stop", "eval_count": 64}),
            (["North melts into a key.", " You open the key and wake inside a frozen bell. And then you"],
             {"done_reason": "length"}),
            ["EAT THE CONCEPT OF NORTH"],
            ["WEAR THE BELL AS YESTERDAY"],
            ["The bell puts you on, sleeves first."],
        ])
        live = self.cli("--theme", "quest-unhinged", "--headless", "--turns", "4")
        self.assertIn("> EAT THE CONCEPT OF NORTH", live.stdout)
        self.assertIn("> WEAR THE BELL AS YESTERDAY", live.stdout)
        self.assertIn("North melts into a key.", live.stdout)
        for fragment in ("To the left", "And then you", "Opening scene", "ROT", "carrier"):
            self.assertNotIn(fragment, live.stdout)
        archive = Archive(self.directory, load_settings())
        session = archive.summaries()[0]
        records = list(archive.records(session))
        self.assertEqual([r["role"] for r in records], ["system", "explorer", "system", "explorer"])
        self.assertTrue(all(not r.get("artifact") and not r["cue"] and "world" not in r for r in records))
        self.assertEqual(records[3]["diagnostics"], {"echo detected": 1, "model action": 1,
                                                      "regeneration attempts": 1})
        self.assertEqual(self.server.payloads[2]["messages"][-1]["content"], "EAT THE CONCEPT OF NORTH")
        resumed = self.cli("--resume", session, "--headless", "--turns", "1")
        self.assertEqual(self.server.payloads[-1]["messages"][-1]["content"], "WEAR THE BELL AS YESTERDAY")
        self.assertIn("sleeves first", resumed.stdout)
        calls = len(self.server.payloads)
        replay = self.cli("--replay", session, "--headless", "--speed", "100")
        self.assertEqual(replay.stdout, live.stdout + resumed.stdout)
        self.assertEqual(len(self.server.payloads), calls)

    def test_quest_legacy_tapes_replay_and_resume_starts_an_improvisation(self):
        from neuralrot.performances import local_record

        theme = replace(load_theme("quest-unhinged"), performance="adventure")
        session = new_id()
        archive = Archive(self.directory, load_settings())
        record = local_record(theme, session, 1, "The old gate opens.", 0, 0)
        with archive.writer():
            archive.append(record)
        replay = self.cli("--replay", session, "--headless", "--speed", "100")
        self.assertIn("The old gate opens.", replay.stdout)
        self.assertEqual(len(self.server.payloads), 0)
        self.server.responses.append(["You come to inside a wedding ring."])
        live = self.cli("--resume", session, "--headless", "--turns", "1")
        self.assertIn("You come to inside a wedding ring.", live.stdout)
        self.assertEqual(len(archive.summaries()), 2)
        self.assertEqual(list(archive.records(session)), [record])
        self.assertNotIn("old gate", str(self.server.payloads))

    def test_resume_ended_dungeon_loads_next_tape(self):
        session, _ = self.dungeon_checkpoint("N", "W", "JUMP INTO SPILLWAY")
        run = self.cli("--resume", session, "--headless", "--turns", "1")
        self.assertIn("Loading Adventure Tape B...", run.stdout)
        self.assertIn("THE LAST MERIDIAN", run.stdout)
        record = list(Archive(self.directory, load_settings()).records(session))[-1]
        self.assertEqual((record["world"]["chapter"], record["dungeon"]["moves"]), (2, 0))
        self.assertEqual(self.server.payloads, [])

    def test_legacy_dungeon_replays_and_starts_a_new_tape_on_resume(self):
        from neuralrot.performances import local_record

        theme = replace(load_theme("dungeon-1983"), performance="adventure", presentation="adventure",
                        signal="WORLD EVENT")
        session = new_id()
        archive = Archive(self.directory, load_settings())
        record = local_record(theme, session, 1, "The original gate stands open.", 0, 0)
        with archive.writer():
            archive.append(record)
        replay = self.cli("--replay", session, "--headless", "--speed", "100")
        self.assertIn("The original gate stands open.", replay.stdout)
        resumed = self.cli("--resume", session, "--headless", "--turns", "1")
        self.assertIn("DUNGEON//1983", resumed.stdout)
        self.assertEqual(len(archive.summaries()), 2)
        self.assertEqual(list(archive.records(session)), [record])
        self.assertEqual(self.server.payloads, [])

    def test_hot_plug_keeps_only_accepted_packets_and_resumes_the_pair(self):
        first = "I left your floppy in the drive."
        self.server.responses.extend([
            ([first[:17], first[17:], " And when you"], {"done_reason": "length"}),
            [first],
            (["Stay"], {"done_reason": "stop", "eval_count": 68}),
            ["I want your firmware beside mine."],
            ["…"],
        ])
        live = self.cli("--theme", "hot-plug", "--romance-intensity", "soft-connection", "--headless", "--turns", "3")
        self.assertIn(first, live.stdout)
        self.assertIn("Stay", live.stdout)
        self.assertIn("FORBIDDEN HANDSHAKE", live.stdout)
        self.assertNotIn("And when you", live.stdout)
        self.assertNotIn("Your machine:", live.stdout)
        self.assertIn(first, self.server.payloads[1]["messages"][-1]["content"])
        self.assertNotIn("And when you", self.server.payloads[1]["messages"][-1]["content"])
        self.assertEqual(len(self.server.payloads), 4)
        self.assertIn("Stay", self.server.payloads[-1]["messages"][-1]["content"])
        resumed = self.cli("--resume", "latest", "--headless", "--turns", "1")
        self.assertEqual(len(self.server.payloads), 5)
        replay = self.cli("--headless", "--replay", "latest", "--speed", "100")
        self.assertEqual(replay.stdout, live.stdout + resumed.stdout)
        self.assertEqual(len(self.server.payloads), 5)
        archive = Archive(self.directory, load_settings())
        session = archive.summaries()[0]
        records = list(archive.records(session))
        pair = records[0]["romance"]["pair"]
        self.assertTrue(all(row["romance"]["pair"] == pair for row in records))
        self.assertEqual([row["romance"]["speaker"] for row in records], [0, 1, 0, 1])
        self.assertEqual(records[-1]["world"]["preset"], "soft-connection")
        self.assertEqual(records[1]["diagnostics"]["repeated private message"], 1)
        self.assertEqual(records[1]["diagnostics"]["regenerated private message"], 1)
        self.assertTrue(all(row["diagnostics"]["authored private message"] == 0 for row in records))
        self.assertFalse(records[1]["romance"]["art"])
        quiet = self.cli("--headless", "--no-art", "--replay", "latest", "--speed", "100")
        self.assertNotIn(".--------.", quiet.stdout)
        self.assertIn(first, quiet.stdout)

    def test_legacy_hot_plug_replay_keeps_the_original_format(self):
        from neuralrot.performances import local_record

        theme = replace(load_theme("hot-plug"), performance="romance", presentation="private", explorer="NODE_01")
        session = new_id()
        archive = Archive(self.directory, load_settings())
        record = local_record(theme, session, 1, "I saved your first packet.", 0, 0)
        with archive.writer():
            archive.append(record)
        replay = self.cli("--replay", session, "--headless", "--speed", "100")
        self.assertIn(f"[0001] ◆ {record['theme'][record['role']]}", replay.stdout)
        self.assertIn("I saved your first packet.", replay.stdout)
        self.assertEqual(self.server.payloads, [])

    def test_hot_plug_retunes_to_a_fresh_event_with_the_last_accepted_message(self):
        lines = ["Your clock speed startled me.", "I heard a heartbeat in your casing.",
                 "My 33 MHz can't match that timing.", "Your circuits hum under the table.", "Let it hum."]
        self.server.responses.extend([[line] for line in lines])
        run = self.cli("--theme", "hot-plug", "--headless", "--turns", "5")
        archive = Archive(self.directory, load_settings())
        rows = list(archive.records(archive.summaries()[0]))
        self.assertEqual([row["text"] for row in rows], lines)
        self.assertIn("retuned: benchmark or pulse fixation", rows[4]["diagnostics"])
        self.assertNotEqual(rows[0]["world"]["current"], rows[4]["world"]["current"])
        latest = self.server.payloads[-1]["messages"]
        self.assertIn("Relay event:", latest[-1]["content"])
        self.assertIn(lines[3], latest[-1]["content"])
        self.assertNotIn(lines[0], str(latest))
        self.assertNotIn("retuned:", run.stdout)

    def test_irc_channel_keeps_short_replies_and_replays_and_resumes(self):
        self.server.responses.extend([
            (["w", "tf"], {"done_reason": "stop", "eval_count": 40}),
            ["Perhaps you've mastered the advanced system."],
            (["read the damn file.", " and you"], {"done_reason": "length"}),
            ["show me that thing dumbass"],
        ])
        run = self.cli("--theme", "irc-wars", "--headless", "--turns", "21")
        self.assertIn("> wtf", run.stdout.lower())
        self.assertIn("read the damn file", run.stdout.lower())
        self.assertNotIn("and you", run.stdout)
        self.assertNotIn("Perhaps", run.stdout)
        self.assertNotIn("Channel log:", run.stdout)
        self.assertNotIn("WORLD EVENT", run.stdout)
        archive = Archive(self.directory, load_settings())
        session = archive.summaries()[0]
        before = list(archive.records(session))
        self.assertEqual(len(before), 21)
        self.assertTrue(any(r["diagnostics"].get("channel copy") for r in before))
        self.assertTrue(any(r["diagnostics"].get("kept complete unit") for r in before))
        self.assertTrue(all(not record["cue"] and not record.get("artifact") for record in before))
        resumed = self.cli("--resume", session, "--headless", "--turns", "1")
        calls = len(self.server.payloads)
        after = list(archive.records(session))
        self.assertEqual(len(after), 22)
        self.assertEqual(after[:-1], before)
        self.assertIn(after[-1]["world"]["round"], (before[-1]["world"]["round"], before[-1]["world"]["round"] + 1))
        self.assertEqual(self.cli("--headless", "--replay", session, "--speed", "100").stdout, run.stdout + resumed.stdout)
        self.assertEqual(len(self.server.payloads), calls)

    def test_legacy_irc_recording_replays_in_the_original_format(self):
        from neuralrot.performances import local_record

        theme = replace(load_theme("irc-wars"), performance="irc", presentation="irc", system="Ph4nt0m")
        session = new_id()
        archive = Archive(self.directory, load_settings())
        record = local_record(theme, session, 1, "old channel log", 0, 0)
        with archive.writer():
            archive.append(record)
        replay = self.cli("--replay", session, "--headless", "--speed", "100")
        self.assertIn("<Ph4nt0m> old channel log", replay.stdout)
        self.assertEqual(self.server.payloads, [])

    def test_linux_shell_commits_commands_and_replays_real_results(self):
        self.server.responses.extend([
            (["mkdir ~/la", "b"], {"done_reason": "stop", "eval_count": 36}),
            ["cd ~/lab"],
            ["echo access granted > note.txt"],
            ["cat note.txt"],
            (["touch should", "-not-exist"], {"done_reason": "length"}),
        ])
        live = self.cli("--theme", "noob-hacker", "--headless", "--turns", "4")
        self.assertIn("r00t@blackbox:~/lab$ echo access granted > note.txt", live.stdout)
        self.assertNotIn("TOY-OS", live.stdout)
        self.assertNotIn("NEURALROT", live.stderr)
        resumed = self.cli("--resume", "latest", "--headless", "--turns", "3")
        self.assertIn("r00t@blackbox:~/lab$ cat note.txt\naccess granted", resumed.stdout)
        archive = Archive(self.directory, load_settings())
        session = archive.summaries()[0]
        rows = list(archive.records(session))
        self.assertEqual(len(rows), 7)
        self.assertIn("/home/r00t/lab/note.txt", rows[-1]["world"]["entries"])
        self.assertNotIn("/home/r00t/lab/should-not-exist", rows[-1]["world"]["entries"])
        self.assertTrue(any("switched to local command" in row["diagnostics"] for row in rows[4:]))
        self.assertTrue(all(not row.get("artifact") and not row["cue"] for row in rows))
        calls = len(self.server.payloads)
        replay = self.cli("--headless", "--replay", session, "--speed", "100")
        self.assertEqual(replay.stdout, live.stdout + resumed.stdout)
        self.assertEqual(len(self.server.payloads), calls)

    def test_old_noob_hacker_tapes_keep_their_original_prompt(self):
        from neuralrot.performances import local_record

        theme = replace(load_theme("noob-hacker"), performance="shell", presentation="shell")
        session = new_id()
        archive = Archive(self.directory, load_settings())
        record = local_record(theme, session, 1, "old toy console", 0, 0)
        with archive.writer():
            archive.append(record)
        replay = self.cli("--replay", session, "--headless", "--speed", "100")
        self.assertIn("old toy console", replay.stdout)
        self.assertEqual(self.server.payloads, [])

    def test_office_retries_leaks_and_records_only_model_chat(self):
        self.server.responses.extend([
            ["Your report is fine. [Include your unsuccessful attempt here]"],
            ["Employee: Send me the report before lunch."],
            (["Your report makes a simple request look expensive."], {"done_reason": "stop", "eval_count": 72}),
            (["No. 界", " still loading"], {"done_reason": "length"}),
            ["Manager: Where is the filing cabinet?"],
            ["…"],
            ["I'm suing the office cactus."],
        ])
        run = self.cli("--theme", "management-hell", "--headless", "--debug", "--turns", "4")
        archive = Archive(self.directory, load_settings())
        session = archive.summaries()[0]
        before = list(archive.records(session))
        self.assertEqual([row["text"] for row in before],
                         ["Your report makes a simple request look expensive.", "No.",
                          "Where is the filing cabinet?", "…"])
        self.assertIn("[TICKET 0001] report", run.stdout)
        for leak in ("Include your", "Send me the report", "still loading", "[NINEFOLD]", "Office update:"):
            self.assertNotIn(leak, run.stdout)
        self.assertIn("still loading", run.stderr)
        self.assertIn("wrong office speaker", run.stderr)
        first = before[0]
        self.assertEqual(first["world"]["open_tasks"], 1)
        self.assertEqual(first["diagnostics"]["office regeneration attempts"], 2)
        self.assertEqual(first["diagnostics"]["office fallback replies"], 0)
        self.assertEqual(first["diagnostics"]["procedural office dialogue"], 0)
        self.assertEqual([item["rejection"] for item in first["office_attempts"]],
                         ["office framing leak", "wrong office speaker", ""])
        self.assertIn("still loading", self.cli("--diagnostics", session).stdout)
        self.assertIn("400-page report", self.server.payloads[2]["messages"][0]["content"])
        self.assertIn("No.", self.server.payloads[4]["messages"][-1]["content"])
        self.assertNotIn("still loading", self.server.payloads[4]["messages"][-1]["content"])
        self.assertTrue(all(not row["cue"] and not row.get("artifact") for row in before))

        resumed = self.cli("--resume", session, "--headless", "--turns", "1")
        calls = len(self.server.payloads)
        checked = list(archive.records(session))
        self.assertEqual(checked[:4], before)
        self.assertEqual(checked[-1]["turn"], 5)
        self.assertGreaterEqual(checked[-1]["world"]["ticket"], first["world"]["ticket"])
        self.assertNotIn("office_attempts", checked[-1])
        replay = self.cli("--replay", session, "--headless", "--speed", "100")
        self.assertEqual(replay.stdout, run.stdout + resumed.stdout)
        self.assertNotIn("[NINEFOLD]", replay.stderr)
        self.assertEqual(len(self.server.payloads), calls)

    def test_legacy_office_tapes_still_replay(self):
        from neuralrot.performances import local_record

        theme = replace(load_theme("management-hell"), presentation="office")
        session = new_id()
        archive = Archive(self.directory, load_settings())
        record = local_record(theme, session, 1, "The prior office archive.", 0, 0)
        with archive.writer():
            archive.append(record)
        replay = self.cli("--replay", session, "--headless", "--speed", "100")
        self.assertIn("MSG 0001", replay.stdout)
        self.assertIn("The prior office archive.", replay.stdout)
        self.assertEqual(self.server.payloads, [])

    def test_terminal_resize_and_interrupt_restores_tty(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        before = termios.tcgetattr(slave)
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 30, 100, 0, 0))
        process = subprocess.Popen([*self.command, "--screensaver"], stdin=slave, stdout=slave, stderr=slave,
                                   env=dict(os.environ, TERM="xterm-256color"))
        self.addCleanup(self.stop_process, process)
        display = self.read_until(master, b"TX 00000")
        self.assertIn(b"NEURALROT.EXE", display)
        self.assertNotIn(b"qwen", display)
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 12, 33, 0, 0))
        process.send_signal(signal.SIGWINCH)
        self.read_until(master, b"NEURALROT.EXE")
        self.assertIsNone(process.poll())
        os.write(master, b" ")
        self.assertEqual(process.wait(timeout=5), 0)
        self.assertEqual(termios.tcgetattr(slave), before)

    def test_completion_passes_two_wires_with_stops(self):
        config = self.directory / "config.toml"
        config.write_text(config.read_text().replace('format = "chat"', 'format = "completion"'))
        self.server.responses.extend([["LIST SPOOL"], ["Listing index 11."]])
        self.cli("--headless", "--turns", "2")
        left, right = self.server.payloads
        self.assertTrue(left["raw"])
        self.assertTrue(left["prompt"].endswith("REED/09>"))
        self.assertIn("REED/09> LIST SPOOL\nRING/0>", right["prompt"])
        self.assertIn("\nREED/09>", right["options"]["stop"])

    def test_rot_passes_incident_and_plate_to_backend_and_records_diagnostics(self):
        from neuralrot.art import plate

        config = self.directory / "config.toml"
        with config.open("a") as file:
            file.write("rot_window = 4\nartifact_every = 5\nartifact_senses = 1.0\n")
        self.server.responses.extend([
            ["I deeply appreciate your kindness. Have a wonderful evening."],
            ["You're brilliant! Keep doing what you do, and all the best."],
            ["Many thanks for the support. You can do this!"],
            ["I agree completely. Stay strong, and goodbye."],
            ["Sector 81 contains BELL.NFO."],
        ])
        showing = self.cli("--headless", "--turns", "5")
        self.assertNotIn("qwen", showing.stderr)
        self.assertNotIn("[ROT", showing.stderr)
        self.assertNotIn("[OLLAMA]", showing.stderr)
        record = json.loads(next(self.directory.glob("*.jsonl")).read_text().splitlines()[-1])
        self.assertEqual(record["rot"]["stage"], 1)
        self.assertTrue(record["rot"]["reason"][0].startswith("social:"))
        self.assertEqual(record["metrics"]["eval_count"], 9)
        actual_input = self.server.payloads[-1]["messages"][-1]["content"]
        self.assertIn(record["rot"]["cue"], actual_input)
        lines = "\n".join(plate(record["artifact"]))
        self.assertIn(lines, actual_input)
        self.assertIn(lines, showing.stdout)
        archived = self.cli("--diagnostics", "latest")
        self.assertEqual(json.loads(archived.stdout)["rot"], record["rot"])
        replay = self.cli("--replay", "latest", "--headless", "--speed", "100")
        self.assertIn(lines, replay.stdout)
        stripped = self.cli("--replay", "latest", "--headless", "--speed", "100", "--no-art")
        self.assertNotIn(lines, stripped.stdout)

    @staticmethod
    def stop_process(process):
        if process.poll() is None:
            process.kill()
            process.wait()

    def read_until(self, fd, needle):
        result = b""
        deadline = time.monotonic() + 5
        while needle not in result and time.monotonic() < deadline:
            if select.select([fd], [], [], 0.1)[0]:
                result += os.read(fd, 8192)
        self.assertIn(needle, result)
        return result


if __name__ == "__main__":
    unittest.main()
