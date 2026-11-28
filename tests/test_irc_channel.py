import json
import random
import unittest
from collections import Counter

from neuralrot.irc_channel import (
    KINDS, PASTES, Channel, Line, critique, load_culture, packet_lines, pick_band, valid_scene, valid_state,
)


class ChannelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.culture = load_culture()

    def test_long_sessions_keep_the_channel_authoritative(self):
        kinds = Counter()
        for seed in range(4):
            channel = Channel(self.culture, str(seed))
            arguments = set()
            for turn in range(1, 1501):
                planned = channel.next(turn)
                if isinstance(planned, Line):
                    self.assertIn(planned.actor, channel.members)
                    planned = channel.chat(planned.actor, planned.fallback)
                scene = channel.scene(planned, turn)
                self.assertTrue(valid_scene(scene))
                self.assertTrue(valid_state(channel.snapshot()))
                kinds[scene["kind"]] += 1
                arguments.add(channel.current)
                if scene["kind"] in ("kick", "quit", "part", "ping"):
                    self.assertNotIn(scene["actor"], channel.members)
                if scene["kind"] == "chat":
                    self.assertIn(scene["actor"], channel.members)
                    self.assertEqual(scene["is_op"], scene["actor"] in channel.ops)
            self.assertEqual(arguments, set(self.culture.topics))
            self.assertLess(len(json.dumps(channel.snapshot())), 3500)
        self.assertEqual(set(kinds), KINDS)

    def test_kick_insists_on_a_real_rejoin_and_state_survives_resume(self):
        channel = Channel(self.culture, "kick")
        channel.begin(channel.rng(1))
        actor = channel.choose(channel.rng(2), ("op",))
        departed = channel.depart("kick", actor, turn=4, body="proof is illegal", delay=5)
        self.assertIn("was kicked", packet_lines(channel.scene(departed, 4))[1][0])
        self.assertTrue(channel.returning[actor][2])
        with self.assertRaisesRegex(ValueError, "absent"):
            channel.chat(actor, "wtf")
        self.assertIsNone(channel.joins(8))
        state = json.loads(json.dumps(channel.snapshot()))
        restored = Channel(self.culture, "kick", state)
        self.assertEqual(restored.snapshot(), state)
        self.assertEqual(restored.joins(9)["actor"], actor)
        self.assertEqual(restored.chat(actor, "wtf")["nick"], restored.nicks[actor])

    def test_flood_and_operator_dispute_update_permissions(self):
        channel = Channel(self.culture, "modes")
        channel.begin(channel.rng(1))
        promoted = channel.event("ops", 2, channel.rng(2))
        name = promoted["body"].split()[-1]
        actor = next(actor for actor, nick in channel.nicks.items() if nick == name)
        _, message = packet_lines(channel.scene(channel.chat(actor, "lol"), 3))
        self.assertEqual(message, ("lol",))
        self.assertTrue(channel.chat(actor, "lol")["is_op"])
        channel.beat = 8
        setting = channel.next(4)
        self.assertEqual(setting["kind"], "mode")
        self.assertEqual(setting["actor"], actor)
        self.assertEqual(channel.modes, "+nts")
        removed = channel.event("ops", 5, channel.rng(5))
        self.assertEqual(removed["body"], "-o " + name)
        self.assertFalse(channel.chat(actor, "lol")["is_op"])
        flood = [channel.event("flood", 6, channel.rng(6)), *[channel.next(turn) for turn in (7, 8, 9)]]
        self.assertEqual([item["body"] for item in flood], ["k", "k", "k", "flood (k)"])
        self.assertEqual(len({item["actor"] for item in flood}), 1)
        self.assertEqual(flood[-1]["kind"], "kick")

    def test_event_and_fresh_topic_change_the_actual_generation_brief(self):
        channel = Channel(self.culture, "facts")
        channel.begin(channel.rng(1))
        previous = channel.current
        packet = channel.event("dcc", 9, channel.rng(9))
        channel.beat = 8
        plan = channel.next(10)
        self.assertIsInstance(plan, Line)
        self.assertIn("offers " + packet["body"], plan.brief)
        channel.chat(plan.actor, "wtf")
        channel.pressure = 4
        changed = channel.next(11, retune=True)
        self.assertEqual(changed["kind"], "topic")
        self.assertNotEqual(channel.current, previous)
        self.assertFalse(channel.history)
        self.assertFalse(channel.incident)

    def test_nick_collision_reserves_a_distinct_name(self):
        channel = Channel(self.culture, "nicks")
        channel.begin(channel.rng(1))
        packet = channel.event("collision", 2, channel.rng(2))
        actor = packet["actor"]
        self.assertNotEqual(packet["body"].casefold(), packet["target"].casefold())
        self.assertEqual(channel.chat(actor, "so")["nick"], packet["target"])
        self.assertTrue(valid_state(channel.snapshot()))
        self.assertIn("already in use", packet_lines(channel.scene(packet, 2))[1][0])

    def test_fragments_complete_units_and_voice(self):
        for value in ("lol", "wtf", "owned", "lame", "ahahahahahahaha", "pics or it didnt happen"):
            self.assertEqual(critique(value, "line", False), (value, ""))
        self.assertEqual(critique("stfu", "line", True), ("stfu", ""))
        self.assertEqual(critique("i put it on disk fourteen and", "line", True)[0], "")
        self.assertEqual(critique("i put it on disk fourteen. maybe the", "line", True)[0], "i put it on disk fourteen.")
        self.assertEqual(critique("read the fucking nfo\x1b[31m", "short", False)[0], "read the fucking nfo")
        for rejected in ("Perhaps you've mastered it.", "reply: lmao", "you're right", "I wrote a kind and thoughtful essay here",
                         "come to http://example.invalid", "/join #somewhere", "I will doxx you"):
            self.assertFalse(critique(rejected, "short", False, "disk sixteen modem")[0])

    def test_style_distribution_and_complete_contextual_pastes(self):
        rng = random.Random(23)
        counts = Counter(pick_band(rng) for _ in range(10000))
        for band, expected in (("reaction", 2500), ("short", 4000), ("line", 2500), ("rant", 1000)):
            self.assertLess(abs(counts[band] - expected), 180)
        channel = Channel(self.culture, "art")
        channel.begin(channel.rng(1))
        actor = channel.choose(channel.rng(2))
        packet = channel.packet("paste", "skull", actor)
        scene = channel.scene(packet, 2)
        self.assertEqual(packet_lines(scene)[1][1:], PASTES["skull"])
        self.assertEqual(packet_lines(scene, art=False)[1], ("paste from the nfo:",))
