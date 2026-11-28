import random
import unittest

from neuralrot.art import GENERATORS, HEIGHT, WIDTH, plate
from neuralrot.engine import Dialogue
from neuralrot.protocol import heading, telemetry
from neuralrot.rot import RotEngine, assess
from neuralrot.settings import load_settings, load_theme, theme_paths

POLITE = [
    "I deeply appreciate your kindness. Have a wonderful evening.",
    "You're brilliant! Keep doing what you do, and all the best.",
    "Many thanks for the support. You can do this!",
    "I agree completely. Stay strong, and goodbye.",
    "That is correct. Your contribution was excellent.",
    "It was my pleasure. Much obliged, and take care.",
]


class DetectionTests(unittest.TestCase):
    def test_paraphrased_politeness(self):
        reasons = assess(POLITE, ("Station A", "Repeater 04"), 0.65)
        self.assertTrue(any(reason.startswith("social:") for reason in reasons), reasons)

    def test_same_construct_rephrased(self):
        stalled = [
            "The committee has confirmed an investigation into the missing relay.",
            "The committee confirms that the relay investigation is still pending.",
            "An investigation into the missing relay remains pending with the committee.",
            "The relay remains missing and the committee confirms an investigation.",
            "The investigation committee confirms the missing relay is still pending.",
            "The missing relay investigation remains with the committee.",
        ]
        self.assertIn("stalled-topic", assess(stalled, ("A", "B"), 0.65))

    def test_recurring_names_with_new_evidence_are_allowed(self):
        records = [
            "Well said, CLOCKFORK. FRIDGE-08 skips 61 seconds whenever the lid opens.",
            "CLOCKFORK's exhibit 7A: an upside-down dial beside the compressor.",
            "Thanks, CLOCKFORK. Tape SPOOL.ROM contains an announcement from the pigeon office.",
            "CLOCKFORK signs the new map: tunnels end behind an inflated rubber seal.",
            "CLOCKFORK finds a cubic shadow on a lens at 04:19.",
            "I agree, CLOCKFORK. Cross-check tape 99 with the elevator inspection slip.",
        ]
        self.assertEqual(assess(records, ("CLOCKFORK", "SPOOLWITNESS"), 0.65), ())

    def test_repeated_poetic_image_can_advance(self):
        records = [
            "The river forgets the shore but keeps the salt.",
            "The salt is a small shore carried inside each fish.",
            "The river seen in a copper mirror flows toward the eye.",
            "The mirror drowns only the sky and leaves the birds dry.",
            "The river that carries this sky was once a crack in a stone.",
            "A stone is rain that has been waiting for a name.",
        ]
        self.assertEqual(assess(records, ("SHIVA", "VISHNU"), 0.65), ())

    def test_changing_numbers_on_social_chatter_do_not_count_as_novelty(self):
        stamped = [f"{line} Stamp {index}." for index, line in enumerate(POLITE)]
        self.assertTrue(any(reason.startswith("social:") for reason in assess(stamped, ("A", "B"), 0.65)))

    def test_overt_assistant_and_name_fixation(self):
        records = [
            "How may I help, Reed?",
            "Reed, Reed, if you have any questions, let me know.",
            "I am here to assist, Reed. How can I assist?",
            "Reed, if you need any help, feel free to reach out.",
        ]
        reasons = assess(records, ("REED", "RING"), 0.65)
        self.assertIn("assistant-register", reasons)
        self.assertIn("name-fixation", reasons)


class InterventionTests(unittest.TestCase):
    def setUp(self):
        self.theme = load_theme("phosphor")
        self.settings = load_settings(rot_window=6, rot_cooldown=2)
        self.rot = RotEngine(self.theme, self.settings, random.Random(22))

    def test_cooldown_and_progressive_intervention(self):
        self.rot.recent.extend(POLITE)
        for turn, stage in zip((7, 10, 13, 16), range(1, 5)):
            plan = self.rot.plan(turn)
            self.assertEqual(plan["stage"], stage)
            self.rot.accept(POLITE[stage], turn, plan)
            self.assertIsNone(self.rot.plan(turn + 1))
            self.assertIsNone(self.rot.plan(turn + 2))
        self.assertEqual(len(self.rot.recent), 1)

    def test_decays_after_healthy_transmissions(self):
        plan = {"stage": 4, "reason": ["manual-fracture"], "cue": "Return to the pump house."}
        self.rot.accept("TAPE-2 reports 0 volts.", 1, plan)
        for turn in range(2, 9):
            self.rot.accept(f"PIPE-{turn} records different type {turn}.", turn, None)
        self.assertEqual(self.rot.stage, 3)

    def test_resume_restores_the_cooldown(self):
        self.rot.restore([{"text": text, "turn": 1 + index} for index, text in enumerate(POLITE)] + [
            {"text": "Much obliged. You make a wonderful partner.", "turn": 7,
             "rot_state": {"stage": 2, "until": 9, "healthy": 1}},
        ])
        self.assertIsNone(self.rot.plan(9))
        self.assertEqual(self.rot.plan(10)["stage"], 3)

    def test_intensity_limits_and_manual_override(self):
        limited = RotEngine(self.theme, load_settings(rot_max_stage=2, rot_cooldown=1))
        limited.recent.extend(POLITE)
        limited.stage = 2
        self.assertEqual(limited.plan(30)["stage"], 2)
        self.assertEqual(limited.plan(30, manual=True)["stage"], 4)
        disabled = RotEngine(self.theme, load_settings(rot_enabled=False))
        self.assertIsNone(disabled.plan(7, retries=9))
        self.assertEqual(disabled.plan(7, manual=True)["stage"], 4)
        pending = {"stage": 1}
        self.assertEqual(limited.plan(7, retries=6, pending=pending)["stage"], 2)

    def test_stages_change_the_actual_prompt_and_persist(self):
        dialogue = Dialogue(self.theme, self.settings)
        for turn, output in enumerate(("READ SECTOR-17", "Receipt 13 counted 9 workers",
                                       "NEWEST EXPLORER MEMORY", "NEWEST SYSTEM MEMORY"), 1):
            dialogue.accept({"role": dialogue.role, "turn": turn, "elapsed": turn,
                             "input": "Old peer input", "text": output})
        for stage in (1, 2):
            plan = {"stage": stage, "cue": f"incident {stage}", "memories": []}
            messages = dialogue.messages(plan["cue"], intervention=plan, style="intercept")
            self.assertIn(f"incident {stage}", messages[-1]["content"])
            self.assertIn("NEWEST SYSTEM MEMORY", messages[-1]["content"])
            self.assertIn("intercepted traffic", messages[-1]["content"])
        plate_spec = {"kind": "hex", "seed": 104, "feed": True}
        plan = {"stage": 3, "cue": "Receipt signed by a pump", "memories": ["Receipt 13 counted 9 workers"]}
        messages = dialogue.messages(plan["cue"], intervention=plan, artifact=plate_spec)
        merged = "\n".join(message["content"] for message in messages)
        self.assertNotIn("NEWEST", merged)
        self.assertIn("READ SECTOR-17", merged)
        self.assertIn("Receipt signed by a pump", merged)
        self.assertIn("\n".join(plate(plate_spec)), merged)
        plan["stage"] = 4
        messages = dialogue.messages("Ring cold starts", intervention=plan)
        merged = "\n".join(message["content"] for message in messages)
        self.assertNotIn("READ SECTOR-17", merged)
        self.assertIn("Receipt 13", merged)
        self.assertIn("new circuit", merged)
        dialogue.accept({"role": "explorer", "turn": 5, "elapsed": 5, "input": messages[-1]["content"],
                         "text": "SCAN NEW RING", "rot": plan})
        self.assertEqual(len(dialogue.history["system"]), 0)
        self.assertIn("Receipt 13", dialogue.messages("")[-1]["content"])

    def test_real_memory_choice_uses_specific_lines(self):
        self.rot.recent.extend(["Thank you for tracing node 55.", "TAPE-07 contains 22 hissing seconds.",
                                "NODE-05 records one unanswered knock.", "Very much obliged."])
        plan = self.rot.plan(20, manual=True)
        self.assertEqual(plan["memories"], ["NODE-05 records one unanswered knock.",
                                            "TAPE-07 contains 22 hissing seconds."])


class PresentationTests(unittest.TestCase):
    def test_all_art_is_bounded_and_reproducible(self):
        for kind in GENERATORS:
            for seed in (0, 1059, 2**32 - 1):
                spec = {"kind": kind, "seed": seed, "feed": True}
                result = plate(spec)
                self.assertEqual(result, plate(spec))
                self.assertTrue(1 <= len(result) <= HEIGHT)
                self.assertTrue(all(len(line) <= WIDTH and "\x1b" not in line for line in result))
        self.assertEqual(plate({"kind": [], "seed": 3, "feed": False}), ())

    def test_theme_formats_and_explicit_sampling_override(self):
        themes = ["brainrot-maximum", "brahman-os", "vapor-199x", "liminal", "radio-ministry", "paranoia-net"]
        self.assertTrue(set(themes) <= theme_paths().keys())
        presentations = {load_theme(theme).presentation for theme in themes}
        self.assertEqual(len(presentations), len(themes))
        brain = load_theme(themes[0])
        self.assertEqual(load_settings(theme_defaults=brain.sampling).temperature, brain.sampling["temperature"])
        self.assertEqual(load_settings(theme_defaults=brain.sampling, temperature=0.55).temperature, 0.55)
        self.assertEqual(heading("fragments", "explorer", "ORB", 4), "")
        self.assertIn("STUDIO", heading("radio", "explorer", "ANNOUNCER-8", 4))
        self.assertIn("00:00:14", telemetry("TX $count UP $clock", 4, "00:00:14", "ABC", 1))
