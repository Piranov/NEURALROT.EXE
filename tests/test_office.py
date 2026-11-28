import json
import unittest
from collections import Counter

from neuralrot.engine import Dialogue
from neuralrot.office import DEADLINES, OfficeLedger, office_reply, valid_office
from neuralrot.settings import load_settings, load_theme


class OfficeTests(unittest.TestCase):
    def test_ticket_actions_update_the_ledger_and_supply_facts(self):
        desk = OfficeLedger()
        order = desk.prepare("explorer", 1, "")
        self.assertEqual(order.action, "assign")
        self.assertEqual(desk.open_tasks, 0)
        self.assertIn("400-page report", desk.brief(order))
        desk.apply(order, 1)
        self.assertEqual((desk.open_tasks, desk.overdue), (1, 1))

        def next_action(role, action):
            return next((turn, event) for turn in range(2, 100)
                        if (event := desk.prepare(role, turn, "")).action == action)

        turn, delivery = next_action("system", "file")
        self.assertIn("FILED", delivery.notice)
        desk.apply(delivery, turn)
        self.assertEqual((desk.open_tasks, desk.overdue), (0, 0))
        turn, revision = next_action("explorer", "reopen")
        self.assertEqual(revision.number, order.number)
        self.assertNotEqual(revision.due, order.due)
        self.assertIn("appendix", desk.brief(revision))
        desk.apply(revision, turn)
        self.assertEqual((desk.open_tasks, desk.overdue), (1, int(DEADLINES[revision.due][1])))

    def test_retune_injects_new_evidence_through_notice_cooldown(self):
        desk = OfficeLedger()
        desk.apply(desk.prepare("explorer", 1, ""), 1)
        old = "[CALENDAR] Your performance review starts at lunch."
        cue = "[HR] Your complaint has been forwarded to your line manager."
        desk.apply(desk.prepare("explorer", 3, old), 3)
        pending = desk.prepare("system", 4, cue)
        self.assertEqual(pending.pending, cue)
        self.assertNotIn(cue, desk.brief(pending))
        desk.apply(pending, 4)
        retune = desk.prepare("explorer", 5, cue, retune=True)
        self.assertEqual(retune.notice, cue)
        self.assertIn(cue, desk.brief(retune))
        desk.apply(retune, 5)
        self.assertEqual(desk.pending_notice, "")

    def test_chat_history_keeps_accepted_dialogue_and_refreshes_on_rot(self):
        theme = load_theme("management-hell")
        desk = Dialogue(theme, load_settings(theme_defaults=theme.sampling))
        notice = "[TICKET 0001] scope changed."
        desk.accept({"role": "explorer", "turn": 1, "elapsed": 1, "office": {"notice": notice},
                     "input": f"Office update: {notice} Scope: 400 pages.\n\n", "text": "Who took my filing cabinet?"})
        messages = desk.office_messages("", None)
        self.assertIn("400 pages", messages[0]["content"])
        self.assertIn(desk.last, messages[-1]["content"])
        desk.accept({"role": "system", "turn": 2, "elapsed": 2, "office": {"notice": ""},
                     "input": "private notes", "text": "Check the roof."})
        cue = "[PAYROLL] Your promotion has been approved at your previous salary."
        normal = desk.office_messages("", None)
        fracture = desk.office_messages(cue, {"stage": 4})
        self.assertNotIn(notice, normal[0]["content"])
        self.assertIn("Check the roof.", normal[-1]["content"])
        self.assertIn(cue, fracture[0]["content"])
        self.assertNotIn("Check the roof.", str(fracture))

    def test_filter_keeps_imperfect_chat_and_rejects_framing_leaks(self):
        for text in ("No", "…", "Didn't you say it was your fault?", "I'm sorry. You owe me overtime.",
                     "Close the spreadsheet. I finished it without you.", "Thanks for nothing.", "*sigh*"):
            self.assertEqual(office_reply(text, "system", ""), (text, ""))
        self.assertEqual(office_reply("Manager: Again?", "explorer", ""), ("Again?", ""))
        for text in ("Employee: Your report is done.", "Boss: Check.\nEmployee: Done.", "Office update: new ticket.",
                     "Your report is done. [Include your work here.]", "[HR] Report received.", "As an AI, I can help.",
                     "Hey [Employee’s Name], where's that report?", "*You look down at the message.*",
                     "I'm really sorry, but I cannot continue that conversation in accordance with our guidelines.",
                     '"Yes, sir," I reply out loud.', "You can continue from there at your own pace."):
            self.assertTrue(office_reply(text, "explorer", "")[1], text)
        self.assertTrue(office_reply("The board ate the projector.", "system", "The board ate the projector.")[1])

    def test_previous_ledger_preserves_counts_without_scripting_state(self):
        desk = OfficeLedger()
        desk.apply(desk.prepare("explorer", 1, ""), 1)
        previous = json.loads(json.dumps(desk.snapshot() | {"dispute": 2, "beat": 3, "next_dispute": 17,
                                                           "recent_moves": ["blame"], "stalled": 1}))
        restored = OfficeLedger()
        restored.restore(previous)
        self.assertEqual(restored.snapshot(), desk.snapshot())
        self.assertEqual((restored.ticket, restored.open_tasks, restored.overdue), (1, 1, 1))

    def test_long_running_ledger_keeps_state_bounded(self):
        desk = OfficeLedger()
        actions = Counter()
        subjects = set()
        for turn in range(1, 1601):
            role = "explorer" if turn % 2 else "system"
            cue = "[CALENDAR] The review is during lunch." if turn % 9 == 0 else ""
            decision = desk.prepare(role, turn, cue)
            actions[decision.action] += 1
            subjects.add(decision.work)
            desk.apply(decision, turn)
            self.assertLessEqual(len(desk.tasks), 8)
            self.assertTrue(valid_office({"open_tasks": desk.open_tasks, "overdue": desk.overdue,
                                          "notice": decision.notice}, desk.snapshot()))
        self.assertEqual(set(actions), {"assign", "reopen", "revise", "file", "progress"})
        self.assertEqual(len(subjects), 12)
        self.assertGreater(actions["progress"], 1400)
