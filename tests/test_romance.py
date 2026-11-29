import json
import unittest
from dataclasses import asdict

from neuralrot.romance import HISTORY_LIMIT, MEMORY_LIMIT, RomanceLink, load_line, loop_reason, valid_scene, valid_state
from neuralrot.romance_art import PLATES, romance_plate
from neuralrot.settings import load_settings, load_theme


class RomanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.line = load_line()
        cls.theme = load_theme("hot-plug")
        cls.settings = load_settings(theme_defaults=cls.theme.sampling)

    def test_cast_has_recognizable_machines_and_cross_era_pairs(self):
        names = {profile.name for profile in self.line.machines}
        self.assertTrue({"Commodore Amiga 1200", "DEC VAX-11/780", "Raspberry Pi Zero", "Macintosh SE/30"} <= names)
        pairs = [RomanceLink(self.line, str(seed)).pair for seed in range(40)]
        self.assertGreater(len(set(pairs)), 20)
        self.assertTrue(any(a.architecture != b.architecture and abs(int(a.vintage) - int(b.vintage)) >= 25
                            for a, b in pairs))

    def test_scheduler_stays_bounded_and_dialogue_continues_between_events(self):
        link = RomanceLink(self.line, "variety")
        pair = link.pair
        events = []
        for turn in range(1, 401):
            link.choose(turn)
            scene = link.scene(turn)
            self.assertTrue(valid_scene(scene))
            self.assertEqual(scene["speaker"], (turn - 1) % 2)
            self.assertEqual(link.pair, pair)
            self.assertEqual(link.scene(turn, art=False)["art"], "")
            if turn == link.event_turn:
                events.append((turn, link.current))
            link.accept(f"I saved packet {turn} for you.", turn)
            self.assertTrue(valid_state(link.snapshot()))
            self.assertLessEqual(len(link.recent), HISTORY_LIMIT)
            self.assertLessEqual(len(link.memories), MEMORY_LIMIT)
            self.assertLess(len(json.dumps(link.snapshot())), 6500)
        self.assertGreater(len({event for _, event in events}), 6)
        self.assertGreater(max(b[0] - a[0] for a, b in zip(events, events[1:])), 8)
        self.assertTrue(link.origin)

    def test_prompts_carry_both_machines_and_the_actual_recent_conversation(self):
        link = RomanceLink(self.line, "private", "thermal-runaway")
        messages = ["Leave it running", "I was hoping you would say that.", "Stay"]
        for turn, text in enumerate(messages, 1):
            link.choose(turn)
            link.accept(text, turn)
        context = link.messages(4, self.theme.system_prompt, self.settings)
        for profile in link.pair:
            for value in (profile.name, profile.os, profile.storage, profile.memory, profile.cooling):
                self.assertIn(value, context[0]["content"])
        self.assertIn("extravagantly devoted", context[0]["content"])
        self.assertIn(messages[-1], context[-1]["content"])
        self.assertEqual([message["role"] for message in context], ["system", "user"])
        self.assertNotIn(messages[1], context[-1]["content"])
        self.assertIn("secretly in love", context[0]["content"])
        with_history = load_settings(theme_defaults=self.theme.sampling, history_pairs=1, format="chat")
        quoted = link.messages(4, self.theme.system_prompt, with_history)
        self.assertEqual([message["role"] for message in quoted], ["system", "user"])
        self.assertIn(messages[1], quoted[-1]["content"])
        self.assertEqual(link.choose(4, manual=True), "manual retune")
        retuned = link.messages(4, self.theme.system_prompt, self.settings, retune="manual retune")
        self.assertIn(self.line.events[link.current].situation, retuned[-1]["content"])
        self.assertIn(messages[-1], retuned[-1]["content"])
        self.assertEqual(len(retuned), 2)

    def test_resume_preserves_outage_and_tape_history(self):
        link = RomanceLink(self.line, "restoration", "soft-connection")
        link.current, link.event_turn, link.reconnect_at = "missed", 9, 14
        scene = link.scene(9)
        link.accept("I left it in the queue.", 9)
        retained = [{"turn": 9, "world": json.loads(json.dumps(link.snapshot())), "romance": scene,
                     "text": "I left it in the queue."}]
        restored = RomanceLink(self.line, "restoration", retained=retained)
        self.assertEqual(restored.snapshot(), link.snapshot())
        self.assertEqual(restored.speaker, 1)
        waiting = restored.messages(10, self.theme.system_prompt, self.settings)
        self.assertIn("storing", waiting[-1]["content"])
        self.assertNotIn("I left it in the queue.", waiting[-1]["content"])
        self.assertEqual(restored.scene(10)["mood"], "lonely")
        restored.choose(14)
        self.assertEqual(restored.scene(14)["kind"], "reconnect")
        self.assertEqual(restored.reconnect_at, 0)
        self.assertIn("queue", restored.messages(14, self.theme.system_prompt, self.settings)[-1]["content"])

    def test_legacy_tape_resumes_with_a_machine_label_and_keeps_visible_fallback_in_history(self):
        a, b = (asdict(p) for p in self.line.machines[:2])
        a.update(name="MOTH-486", nickname="Moth")
        b.update(name="PETAL", nickname="Petal")
        saved = {"schema": 1, "pair": [a, b], "preset": "hot-plug", "number": 3, "step": 1,
                 "last_notice": 5, "last_retune": 0, "stalls": 0, "current": "hello", "term": "RS-232",
                 "recall": "", "origin": "They met at midnight.", "previous": "I kept the first packet for you.",
                 "recent": [], "memories": [], "episodes": [], "terms": []}
        self.assertTrue(valid_state(saved))
        lines = [{"turn": 5, "world": saved, "romance": {"speaker": 0}, "text": saved["previous"]}]
        link = RomanceLink(self.line, "legacy", retained=lines)
        self.assertEqual(link.pair[0].name, "Intel 486DX2 / DOS 6.22")
        self.assertEqual(link.pair[1].name, "Commodore Amiga 1200")
        self.assertEqual(link.snapshot()["origin"], saved["origin"])
        self.assertEqual(link.reply(saved["previous"])[1], "repeated private message")

    def test_filter_allows_brevity_and_minor_inconsistencies(self):
        link = RomanceLink(self.line, "issue")
        for text in ("Stay", "…", "<3", "I adore you.", "I think I ran your OS once in a dream."):
            self.assertEqual(link.reply(text), (text, ""))
        other, own = link.labels
        self.assertEqual(link.reply(f"{own}: Stay"), ("Stay", ""))
        self.assertEqual(link.reply(f"I'm {other}.")[1], "wrong private speaker")
        self.assertEqual(link.reply(f"{other}: Stay")[1], "wrong private speaker")
        alias = other.partition(" / ")[0].replace(" ", "")
        self.assertEqual(link.reply(f"**{alias}:** Stay")[1], "wrong private speaker")
        self.assertEqual(link.reply(f"Message from {own}: Stay"), ("Stay", ""))
        self.assertTrue(link.reply("Relay event: I left your cable plugged in.")[1])
        self.assertTrue(link.reply("Here is an example of what you could write.")[1])
        self.assertTrue(link.reply(" \n\x1b[31m ")[1])

    def test_loop_detector_preserves_affection_and_finds_repeated_exchanges(self):
        values = ["Your clock speed is too fast for me.", "I can't keep up with your heartbeat.",
                  "My 33 MHz cannot match the pulse of your circuits.",
                  "Your circuits hum as my clock speed struggles to keep up."]
        self.assertEqual(loop_reason(values, ()), "benchmark or pulse fixation")
        self.assertEqual(loop_reason(["Stay", "Yes"] * 3, ()), "repeated exchange")
        affection = ["Your floppy is still in my drive, and I like leaving it there.",
                     "I love you. I made your name the label on my oldest volume.",
                     "You make my voltage regulator nervous when you ask me to stay.",
                     "It was a repair dongle. I'd never give anyone else the good SCSI cable."]
        self.assertEqual(loop_reason(affection, ("Macintosh SE/30", "Commodore 64")), "")

    def test_assistant_drift_cuts_contaminated_history_without_forcing_an_event(self):
        posts = [
            "Your creativity inspires me. Let's share stories together!",
            "I can't wait for our next journey and exciting discoveries.",
            "Keep sharing! Looking forward to more adventures. Chat soon!",
            "Your exciting innovations make me want to catch up. Chat soon!",
        ]
        self.assertEqual(loop_reason(posts, ()), "assistant drift")
        polite = ["Tell me about the latest updates.", "It's exciting when technology evolves.",
                  "I'm at the forefront of what's new in computing.", "The latest hardware updates are amazing."]
        self.assertEqual(loop_reason(polite, ()), "assistant drift")
        affectionate = ["I miss the heat from your fan.", "Stay until my drive spins down.",
                        "I want to hear you read that file.", "Take me with you on your next adventure."]
        self.assertFalse(loop_reason(affectionate, ()))
        link = RomanceLink(self.line, "clean-connection")
        link.choose(1)
        for turn, post in enumerate(posts, 1):
            link.accept(post, turn)
        link.memories.append("Riven previously wrote: Looking forward to another adventure!")
        fact = "The relay held their messages until midnight."
        link.memories.append(fact)
        current = link.current
        reason = link.choose(5, loop_reason(posts, link.labels))
        self.assertEqual((link.current, link.last_retune), (current, 5))
        prompt = link.messages(5, self.theme.explorer_prompt, self.settings, retune=reason)
        self.assertFalse(any(post in str(prompt) for post in posts))
        self.assertNotIn("Riven", str(prompt))
        self.assertIn("secretly in love", prompt[0]["content"])
        self.assertIn(fact, link.memories)
        self.assertIn("Private memory:", prompt[0]["content"])
        self.assertEqual(len(link.recent), 4)

    def test_unsegmented_repetition_gets_a_fresh_event_without_the_stuck_reply(self):
        base = "每次通过电子邮件遇见你时让我感到惊喜和温暖这些小小的通信让我们紧密相连"
        values = [opening + base + closing for opening, closing in (("你好", "谢谢你"), ("很高兴", "再次见面"),
                                                                    ("亲爱的", "非常开心"), ("早安", "永远"))]
        self.assertEqual(loop_reason(values, ()), "repeated private imagery")
        link = RomanceLink(self.line, "fresh")
        for turn, text in enumerate(values, 1):
            link.choose(turn)
            link.accept(text, turn)
        self.assertEqual(link.reply(values[0] + "！")[1], "repeated private message")
        reason = link.choose(5, "repeated private imagery")
        prompt = link.messages(5, self.theme.explorer_prompt, self.settings, retune=reason)
        self.assertIn(self.line.events[link.current].situation, prompt[-1]["content"])
        self.assertNotIn(values[-1], prompt[-1]["content"])
        self.assertEqual(link.recent[-1][1], values[-1])
        link.accept("Is that an attachment?", 5)
        later = link.messages(6, self.theme.system_prompt, self.settings)
        self.assertNotIn(values[-1], str(later))
        self.assertIn("Is that an attachment?", later[-1]["content"])

    def test_plates_fit_and_only_animated_packet_changes(self):
        for name, rows in PLATES.items():
            width = max(map(len, rows))
            self.assertEqual(romance_plate(name, width), rows)
            self.assertFalse(romance_plate(name, width - 1))
        a, b = (romance_plate("terminals", 60, tick) for tick in (0, 3))
        self.assertEqual(a[:-1], b[:-1])
        self.assertEqual(len(a[-1]), len(b[-1]))
        self.assertNotEqual(a[-1], b[-1])
