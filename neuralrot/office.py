"""Ticket decisions for the Ninefold Systems messenger."""

import re
from dataclasses import dataclass

from .text import SENTENCE_END, bounded_text, clean, complete_sentences
from .worlds import Ledger

MAX_TASKS = 10**9
# Subject, initial order, revised order, concrete employee snag.
WORK = (
    ("report", "Cut the 400-page report to one slide.", "Restore the appendix at full size on the same slide.",
     "The appendix is still 399 pages long."),
    ("calendar", "Attend three mandatory meetings at 09:00.", "Be in the room for all three. Attendance by phone won't count.",
     "Two of the meetings booked my chair in different buildings."),
    ("budget", "Reduce the department budget by 140 percent.", "Keep the savings and put the missing salaries back in.",
     "The budget starts charging interest below zero."),
    ("retrospective", "Write the retrospective for the project that starts next week.", "Add a section on lessons already learned.",
     "I can only find a launch date. The retrospective asks for a failure date."),
    ("database", "Put the company database into PowerPoint.", "Make the slides searchable. The database can stay offline.",
     "The slide deck hangs as soon as I paste the second table."),
    ("printer", "Write a performance review for the printer.", "Give the printer a promotion. Cover its old duties yourself.",
     "The printer has been sitting on the first page of its review."),
    ("process notes", "Document every undocumented process.", "Strip out anything already documented. Keep the numbering continuous.",
     "The only documented process is the approval form for new documentation."),
    ("meeting list", "Book a meeting to reduce the number of meetings.", "Add a daily meeting to track the reduction.",
     "The meeting list now has two rows for every meeting it removes."),
    ("spreadsheet", "Reconcile the two finance spreadsheets.", "Keep both totals. Finance wants them on the same line.",
     "One spreadsheet records the refund as a sale. The other has the opposite sign."),
    ("survey", "Complete the anonymous survey with your full name at the top.", "Attach everyone's names. Leave the anonymity box checked.",
     "The survey marks my name as a mandatory attachment."),
    ("induction", "Train your replacement in both of your current jobs.", "Deliver the induction again. Your replacement has been transferred upstairs.",
     "The induction calendar lists me as both the trainer and the vacancy."),
    ("handover", "Write the handover for the holiday you requested.", "Cancel the holiday and cover your own handover.",
     "My handover says the person covering me is also me."),
)
FOLLOW_UP = (
    "The page references cover the title of the report.",
    "The calendar marks the walk between buildings as a personal appointment.",
    "Finance rejected the budget because the new total has a minus sign.",
    "The review form won't accept a date past the launch day.",
    "PowerPoint counted each deleted record as a new slide.",
    "The printer's old duties include printing its own job description.",
    "The deleted notes took the approval page with them.",
    "The invitation to cancel the meetings has been accepted by every meeting.",
    "Finance needs the totals to match before I can submit the discrepancy.",
    "The anonymous link greets me by name.",
    "The induction form asks for my replacement's signature before they'll hire one.",
    "The handover calendar has given me a second shift on the same dates.",
)
DEADLINES = (
    ("at 03:42 yesterday", True),
    ("before lunch", False),
    ("yesterday", True),
    ("in eight minutes", False),
    ("last Friday", True),
    ("before this meeting ends", False),
    ("before you received it", True),
    ("at 06:00 Sunday", False),
)
FILED_CRITICISM = (
    "It arrived early. I assume you skipped the review.",
    "Following the instructions word for word is a poor substitute for initiative.",
    "I would have preferred you to ask before deciding it was finished.",
    "I put my name on your draft. You can fix it before anyone reads it.",
    "The detail is excessive. I still expect you to account for every omission.",
    "You had time to finish it. Clearly I underestimated your capacity.",
)
OPEN_CRITICISM = (
    "If you needed clarification, you should have known sooner.",
    "I scheduled the extra meeting. You should have planned around it.",
    "I said it could wait. I didn't say you could stop doing it.",
    "Overtime is for people who couldn't finish during paid hours.",
    "I didn't ask for a damn explanation.",
    "You made the schedule without asking. That's initiative in exactly the wrong direction.",
)
APOLOGIES = ("I'm sorry.", "Sorry, I should have flagged this sooner.", "I apologize.", "I'm sorry to raise this again.")
PLACEHOLDER = re.compile(
    r"\[|\]|[{}<>]|\x60|^\s*(?:[-*#]|MANAGER\s*:|EMPLOYEE\s*:)|\b(?:DIR-004|EMP-819)\b|"
    r"\b(?:include your|detail any|describe your|insert (?:your|here)|provide (?:a brief|details)|"
    r"unsuccessful attempt here|unexpected issues that arose|write (?:one|a short)|"
    r"next transmission|as an ai|as a language model|sample reply|in this scenario|"
    r"outstanding tickets|the ticket update reads|last message from|inbox received|add one specific|"
    r"let me know|feel free|happy to help|any inconvenience|"
    r"thank you for|as per your request|i apologize for any confusion|perhaps we can clarify|"
    r"i(?:'ll| will) (?:make sure to|ensure))\b", re.I
)
MANAGER_WRONG = re.compile(
    r"\b(?:sorry|apolog\w+|thank(?:s| you)?|appreciat\w+|you(?:'re| are) right|"
    r"my mistake|my fault|i was wrong|i (?:take|accept) (?:full )?responsibility|i understand|"
    r"i(?:'ll| will) (?:try|finish|work on|submit|send|prepare|fix|complete)|"
    r"we(?:'ll| will| can) (?:work|help|try|figure|solve)|take your time|take a break|i(?:'ll| will) help|"
    r"good job|well done|take care|you deserve|i (?:know|see) how (?:busy|hard)|"
    r"i (?:didn'?t|couldn'?t) (?:finish|file|write|submit)|i(?:'m| am) (?:working|trying|waiting))\b", re.I
)
EMPLOYEE_WRONG = re.compile(
    r"(?:^|(?<=[.!?])\s+)(?:please\s+)?(?:send|file|finish|rewrite|redo|prepare|assign|stop|deliver|close|complete|"
    r"reconcile|submit|attend|move|cut|take|give|change|explain|put|schedule|restore|remove|do)\b|"
    r"\b(?:you (?:must|need to|are (?:expected|required) to)|i (?:want|expect|need) you to|"
    r"i assigned you|i(?:'m| am) assigning|i(?:'m| am) your (?:boss|manager)|as your manager|you report to me|"
    r"your performance|you have until|i(?:'ll| will) (?:assign|reassign))\b", re.I
)
DEADLINE_OR_RESULT = re.compile(
    r"\b(?:by (?:yesterday|tomorrow|last|next|lunchtime|noon|midnight|"
    r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|\d)|"
    r"deadline is|i want it|due (?:at|in|by|now)|[0-2]?\d:[0-5]\d|"
    r"i (?:have |already )?(?:filed|finished|closed|completed|submitted)|"
    r"i've (?:filed|finished|closed|completed|submitted)|"
    r"i (?:haven't|didn't|can't) (?:yet )?(?:filed|finished|closed|completed|submitted|file|finish|close|complete|submit))\b", re.I
)
NOTICE_REPLY = (
    ("complaint", "Anything you can take to HR, you can put in the report.", "I'm sorry. I thought the HR form went to HR."),
    ("absence", "If you can sleep through it, it can't be that much work.", "I'm sorry. My phone was on the charger while I slept."),
    ("survey", "Anonymous is how the results will be published. I need to know who wrote them.", "I'm sorry. I typed my name in the box marked Anonymous."),
    ("wellness", "Your availability should reflect your commitment to wellness.", "I'm sorry. The seminar invite was sent to my personal calendar too."),
    ("overtime", "Overtime is a privilege. Don't ask me to fund it as well.", "I'm sorry. The overtime form asks why I'm still in the building."),
    ("performance review", "You can eat once we've discussed your use of time.", "I'm sorry. The lunch slot was the only break left in my calendar."),
    ("lunch", "Compliance is a condition of your lunch break.", "I'm sorry. I left the lunch request pending."),
    ("promotion", "The title is the compensation. You should know how rare that is.", "I'm sorry. The new title appears twice on the same payslip."),
    ("retroactive", "Payroll has already had this discussion. Get back to your work.", "I'm sorry. I didn't know that would come out of the same payslip."),
)
MANAGER_BARB = re.compile(r"\b(?:excuse|i didn't ask|i don't pay|you had one|you were paid|i expect|"
                          r"your problem|you can explain|your judgment|spare me)\b", re.I)
APOLOGY = re.compile(r"\b(?:sorry|i apologiz\w+|my fault)\b", re.I)


@dataclass(frozen=True)
class Decision:
    action: str
    number: int
    work: int
    due: int
    line: str
    fallback: str
    notice: str = ""
    external: str = ""
    pending: str = ""


@dataclass
class OfficeLedger(Ledger):
    work: int = -1
    due: int = 0
    filed: bool = False
    open_tasks: int = 0
    overdue: int = 0
    last_notice: str = ""
    pending_notice: str = ""
    notice_turn: int = 0
    stalled: int = 0

    def restore(self, state):
        if not valid_office_state(state):
            return
        super().restore(state)
        for key in ("work", "due", "filed", "open_tasks", "overdue", "last_notice", "notice_turn", "stalled"):
            setattr(self, key, state[key])
        self.pending_notice = state.get("pending_notice", "")

    def snapshot(self):
        return {**super().snapshot(), "schema": 1,
                **{key: getattr(self, key) for key in ("work", "due", "filed", "open_tasks", "overdue",
                                                       "last_notice", "pending_notice", "notice_turn", "stalled")}}

    def prepare(self, role, turn, cue):
        index = (turn - 1) // 2
        cue = cue if cue != self.last_notice else ""
        waiting = self.pending_notice or cue
        notice = waiting if turn - self.notice_turn >= 2 else ""
        pending = (cue if cue != notice else "") if notice else waiting
        external = notice or (self.last_notice if turn - self.notice_turn == 1 else "")
        notification = next(((manager, employee) for word, manager, employee in NOTICE_REPLY
                               if word in external.casefold()), None)
        if role == "explorer":
            duplicate = self.work >= 0 and not self.filed and index % 7 == 5
            revise = self.work >= 0 and not duplicate and (self.filed or index % 4 in (1, 3))
            work = self.work if revise or duplicate else (self.ticket + index) % len(WORK)
            subject, first, revision, _ = WORK[work]
            due = (index * 3 + bool(external)) % len(DEADLINES)
            if external and not DEADLINES[due][1]:
                due = (due + 1) % len(DEADLINES)
            if revise and due == self.due:
                due = (due + 2) % len(DEADLINES)
            ticket = self.ticket if revise else min(MAX_TASKS, self.ticket + 1)
            action = ("reopen" if self.filed else "revise") if revise else "assign"
            order = f"File a second copy of the {subject} under HR review." if duplicate else revision if revise else first
            complaints = FILED_CRITICISM if self.filed else OPEN_CRITICISM
            if revise and not notice and index % 3 == 1 and (not self.notice_turn or turn - self.notice_turn >= 4):
                old, changed = (deadline_name(DEADLINES[key][0]) for key in (self.due, due))
                notice = f"[TICKET {ticket:04d}] Deadline changed from {old} to {changed}."
            complaint = "This has already had more of my attention than it deserves." if not index else complaints[index % len(complaints)]
            return Decision(action, ticket, work, due, f"{order} I want it {DEADLINES[due][0]}.",
                            notification[0] if notification else complaint, notice, external, pending)
        work = max(0, self.work)
        subject, _, _, snag = WORK[work]
        if index % 2:
            snag = FOLLOW_UP[work]
        filed = index % 3 == 0 and not self.filed
        if filed:
            line = f"I've filed the {subject}. {snag}"
        else:
            line = f"I'm still working on the {subject}. {snag}"
        return Decision("file" if filed else "progress", self.ticket, work, self.due, line,
                        notification[1] if notification else APOLOGIES[index % len(APOLOGIES)], notice, external, pending)

    def brief(self, decision, role, previous):
        subject = WORK[decision.work][0]
        details = [f"Ticket {decision.number:04d}, {subject}. The ticket update reads: {decision.line}"]
        if previous:
            label = "EMP-819" if role == "explorer" else "DIR-004"
            details.append(f"Last message from {label}: {previous}")
        if decision.external:
            details.append(f"Inbox received: {decision.external}")
        details.append("Add one specific complaint about their work." if role == "explorer"
                       else "Add one short apology or a specific obstacle. Keep the existing ticket status.")
        return "\n".join(details)

    def issue(self, value, role, decision):
        raw = clean(value).strip()
        if not raw or PLACEHOLDER.search(raw):
            return "", "placeholder or speaker label"
        finished = complete_sentences(" ".join(raw.split()))
        limit = 105 if role == "explorer" else 155
        sentences = []
        start = 0
        for end in SENTENCE_END.finditer(finished):
            text = finished[start:end.end()].strip()
            if text and complete_sentences(text) == text:
                sentences.append(text)
                start = end.end()
        eligible = [text for text in sentences if len(text) <= limit]
        if not eligible:
            return "", "unfinished or overlong message"
        line = finished.replace("’", "'")
        if role == "explorer" and MANAGER_WRONG.search(line):
            return "", "manager lost role"
        if role == "system" and EMPLOYEE_WRONG.search(line):
            return "", "employee lost role"
        if DEADLINE_OR_RESULT.search(line):
            return "", "invented ticket result or deadline"
        anchors = WORK[decision.work][0].split() + re.findall(r"\w{6,}", decision.external.casefold())
        for text in eligible:
            folded = text.casefold()
            if folded in decision.line.casefold():
                continue
            grounded = any(anchor in folded for anchor in anchors)
            if role == "explorer" and (MANAGER_BARB.search(folded) or grounded and re.search(r"\b(?:you|your)\b", folded)):
                return text, ""
            if role == "system" and (APOLOGY.search(folded) or grounded and re.search(r"\b(?:i|my)\b", folded)):
                return text, ""
        return "", "generic reply"

    def apply(self, decision, reply, turn, rejected):
        action = decision.action
        if action in ("assign", "reopen"):
            self.open_tasks = min(MAX_TASKS, self.open_tasks + 1)
            if DEADLINES[decision.due][1]:
                self.overdue = min(self.open_tasks, self.overdue + 1)
        elif action in ("revise", "file") and DEADLINES[self.due][1] and not self.filed:
            self.overdue = max(0, self.overdue - 1)
        if action == "revise" and DEADLINES[decision.due][1]:
            self.overdue = min(self.open_tasks, self.overdue + 1)
        if action == "file":
            self.open_tasks = max(0, self.open_tasks - 1)
            self.filed = True
        elif action != "progress":
            self.ticket, self.work, self.due = decision.number, decision.work, decision.due
            self.filed = False
        if action != "progress":
            subject = WORK[decision.work][0]
            row = f"{self.ticket:04d} {subject} / {'FILED' if self.filed else DEADLINES[self.due][0]}"
            self.tasks = ([task for task in self.tasks if not task.startswith(f"{self.ticket:04d} ")] + [row])[-8:]
        if decision.notice:
            self.last_notice, self.notice_turn = decision.notice, turn
        self.pending_notice = decision.pending
        self.stalled = min(4, self.stalled + 1) if rejected else 0
        return f"{reply or decision.fallback} {decision.line}"

def deadline_name(value):
    return value[3:] + " from now" if value.startswith("in ") else value.removeprefix("at ")


def valid_office_state(state):
    if not isinstance(state, dict) or type(state.get("schema")) is not int or state["schema"] != 1:
        return False
    for key, low, high in (("ticket", 0, MAX_TASKS), ("work", -1, len(WORK) - 1), ("due", 0, len(DEADLINES) - 1),
                           ("open_tasks", 0, MAX_TASKS), ("overdue", 0, MAX_TASKS), ("stalled", 0, 4),
                           ("notice_turn", 0, 10**12)):
        value = state.get(key)
        if type(value) is not int or not low <= value <= high:
            return False
    tasks = state.get("tasks")
    return (type(state.get("filed")) is bool and state["overdue"] <= state["open_tasks"]
            and isinstance(tasks, list) and len(tasks) <= 8 and all(bounded_text(task, 120) for task in tasks)
            and (state.get("last_notice") == "" or valid_notice(state.get("last_notice")))
            and (state.get("pending_notice", "") == "" or valid_notice(state.get("pending_notice"))))


def valid_notice(value):
    return bounded_text(value, 160) and bool(re.match(r"^\[(?:HR|CALENDAR|PAYROLL|COMPLIANCE|TICKET \d{4,10})\] ", value))


def valid_office(scene, state):
    if not isinstance(scene, dict) or not valid_office_state(state):
        return False
    return (all(type(scene.get(key)) is int and scene[key] == state[key] for key in ("open_tasks", "overdue"))
            and (scene.get("notice") == "" or valid_notice(scene.get("notice"))))
