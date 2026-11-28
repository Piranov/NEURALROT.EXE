import json
import unittest
from collections import Counter
from dataclasses import replace

from neuralrot.office import DEADLINES, OfficeLedger, repeated, valid_office
from neuralrot.text import complete_sentences


class OfficeTests(unittest.TestCase):
    def test_real_ticket_counts_revision_and_filing_agree(self):
        desk = OfficeLedger()
        order = desk.prepare("explorer", 1, "")
        self.assertEqual(order.action, "assign")
        self.assertEqual(desk.open_tasks, 0)
        manager = desk.apply(order, "", 1, True)
        self.assertIn("400-page report", manager)
        self.assertEqual((desk.open_tasks, desk.overdue), (1, 1))
        delivered = desk.prepare("system", 2, "")
        self.assertEqual(delivered.action, "file")
        self.assertIn("I've filed the report.", desk.apply(delivered, "", 2, True))
        self.assertEqual((desk.open_tasks, desk.overdue), (0, 0))
        revision = desk.prepare("explorer", 3, "")
        self.assertEqual(revision.action, "reopen")
        self.assertEqual(revision.number, order.number)
        self.assertNotEqual(revision.due, order.due)
        self.assertIn("Restore the appendix", desk.apply(revision, "", 3, True))
        self.assertEqual(desk.open_tasks, 1)
        self.assertEqual(desk.overdue, int(DEADLINES[revision.due][1]))

    def test_notifications_change_the_real_brief_and_survive_resume(self):
        desk = OfficeLedger()
        for turn in range(1, 6):
            role = "explorer" if turn % 2 else "system"
            desk.apply(desk.prepare(role, turn, ""), "", turn, True)
        cue = "[HR] Your complaint has been forwarded to your line manager."
        ordinary = desk.prepare("system", 6, "")
        assigned = desk.prepare("system", 6, cue)
        self.assertNotEqual(desk.brief(ordinary, ""), desk.brief(assigned, ""))
        self.assertIn(cue, desk.brief(assigned, ""))
        self.assertIn("HR form", desk.apply(assigned, "", 6, True))
        resumed = OfficeLedger()
        resumed.restore(json.loads(json.dumps(desk.snapshot())))
        self.assertEqual(resumed.snapshot(), desk.snapshot())
        self.assertIn(cue, resumed.brief(resumed.prepare("explorer", 7, ""), ""))

    def test_cooldown_defers_notification_instead_of_leaking_its_reply(self):
        desk = OfficeLedger()
        for turn in (1, 2, 3):
            role = "explorer" if turn % 2 else "system"
            desk.apply(desk.prepare(role, turn, ""), "", turn, True)
        notice = "[HR] Your complaint has been forwarded to your line manager."
        wait = desk.prepare("system", 4, notice)
        self.assertNotIn(notice, desk.brief(wait, ""))
        desk.apply(wait, "", 4, True)
        self.assertEqual(desk.pending_notice, notice)
        desk.apply(desk.prepare("explorer", 5, ""), "", 5, True)
        delivered = desk.prepare("system", 6, "")
        self.assertEqual(delivered.notice, notice)
        self.assertIn(notice, desk.brief(delivered, ""))

    def test_role_confusion_and_placeholders_are_rejected(self):
        desk = OfficeLedger()
        first = desk.prepare("explorer", 1, "")
        self.assertEqual(desk.issue("Your report makes the department look idle.", "explorer", first)[1], "")
        for leaked in ("[Include your unsuccessful attempt here]", "Detail any complications or unexpected issues that arose.",
                       "Your report is complete. [Add a closing apology.]", "MANAGER: Your report is complete.",
                       "I'm sorry I didn't finish the report.", "Thank you for the report.", "Good job on your report.",
                       "I accept responsibility for your bad report.",
                       "Ticket reported and escalated.",
                       '"Report from Ninefold Systems—urgent matter regarding product implementation."',
                       "Your report has learned"):
            self.assertFalse(desk.issue(leaked, "explorer", first)[0], leaked)
        desk.apply(first, "", 1, True)
        reply = desk.prepare("system", 2, "")
        self.assertEqual(desk.issue("I'm sorry about the report.", "system", reply)[1], "")
        for wrong in ("Send me the report.", "I'm sorry, but you need to finish the report.",
                      "I'm sorry about the report. Please submit your hours.", "I haven't finished the report.",
                      "I apologize for any confusion, and thank you for your instructions.",
                      "I'm sorry about the report. I can get it done by Friday.",
                      "Hello, sir. May I ask about my leave?",
                      "I've got reports due next week.",
                      "I'll address that now, but perhaps we can clarify the report?",
                      "As your manager, I expect the report."):
            self.assertFalse(desk.issue(wrong, "system", reply)[0], wrong)
        self.assertEqual(desk.issue("I'm sorry about the report. I was", "system", reply)[0],
                         "I'm sorry about the report.")

    def test_role_specific_short_replies_and_repeated_shapes(self):
        desk = OfficeLedger()
        first = desk.prepare("explorer", 1, "")
        short = replace(first, move="dismiss", line="")
        self.assertEqual(desk.issue("No.", "explorer", short)[0], "No.")
        self.assertEqual(desk.issue("Again?", "explorer", short)[0], "Again?")
        self.assertEqual(desk.issue("Unacceptable.", "explorer", desk.prepare("explorer", 1, ""))[1],
                         "generic ticket reaction")
        desk.apply(first, "", 1, True)
        reply = desk.prepare("system", 2, "")
        self.assertEqual(desk.issue("Understood", "system", reply)[0], "Understood.")
        self.assertFalse(desk.issue("Fine, make it so.", "system", reply)[0])
        recent = ["I'm sorry. I'm still working on the report.", "I'm sorry about the spreadsheet."]
        self.assertTrue(repeated("I apologize for the banner.", recent))
        self.assertFalse(repeated("I apologize for the banner.", recent[:1]))
        self.assertTrue(repeated("I want it before lunch. Move the meeting.",
                                 ["Reprint the report. I want it yesterday.", "I want it last Friday."]))

    def test_dispute_continues_across_restore_and_defers_notices(self):
        desk = OfficeLedger()
        for turn in range(1, 8):
            role = "explorer" if turn % 2 else "system"
            desk.apply(desk.prepare(role, turn, ""), "", turn, True)
        self.assertGreaterEqual(desk.dispute, 0)
        self.assertEqual(desk.beat, 1)
        restored = OfficeLedger()
        restored.restore(json.loads(json.dumps(desk.snapshot())))
        cue = "[CALENDAR] Your performance review starts at lunch."
        next_step = restored.prepare("system", 8, cue)
        self.assertEqual((next_step.dispute, next_step.beat), (desk.dispute, 2))
        self.assertEqual(next_step.pending, cue)
        self.assertEqual(next_step.action, "progress")
        self.assertEqual(restored.prepare("system", 8, cue), desk.prepare("system", 8, cue))

    def test_previous_ledger_checkpoint_resumes_with_default_conversation_state(self):
        desk = OfficeLedger()
        desk.apply(desk.prepare("explorer", 1, ""), "", 1, False)
        previous = desk.snapshot()
        for key in ("dispute", "beat", "next_dispute", "recent_moves"):
            previous.pop(key)
        restored = OfficeLedger()
        restored.restore(previous)
        self.assertEqual((restored.ticket, restored.open_tasks, restored.overdue), (1, 1, 1))
        self.assertEqual((restored.dispute, restored.beat, restored.recent_moves), (-1, 0, []))
        self.assertEqual(restored.prepare("system", 2, "").action, "file")

    def test_long_running_ledger_keeps_messages_and_state_bounded(self):
        desk = OfficeLedger()
        actions = Counter()
        subjects = set()
        for turn in range(1, 1601):
            role = "explorer" if turn % 2 else "system"
            cue = "[CALENDAR] The review is during lunch." if turn % 9 == 0 else ""
            decision = desk.prepare(role, turn, cue)
            actions[decision.action] += 1
            subjects.add(decision.work)
            text = desk.apply(decision, "", turn, True)
            self.assertEqual(complete_sentences(text), text)
            self.assertLessEqual(len(desk.tasks), 8)
            self.assertLessEqual(len(desk.recent_moves), 10)
            self.assertTrue(valid_office({"open_tasks": desk.open_tasks, "overdue": desk.overdue,
                                          "notice": decision.notice}, desk.snapshot()))
        self.assertEqual(set(actions), {"assign", "reopen", "revise", "file", "progress"})
        self.assertEqual(len(subjects), 12)
        self.assertGreater(actions["progress"] * 2, 1600)
        self.assertGreater(desk.open_tasks, len(desk.tasks))
