"""Ticket decisions for the Ninefold Systems messenger."""

import random
import re
from dataclasses import dataclass, field

from .text import bounded_text, clean, complete_sentences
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
PLACEHOLDER = re.compile(
    r"\[|\]|[{}<>]|\x60|^\s*(?:[-*#]|MANAGER\s*:|EMPLOYEE\s*:)|\b(?:DIR-004|EMP-819)\b|"
    r"^\W*(?:hello|hi|dear|report from ninefold systems)\b|"
    r"\b(?:include your|detail any|describe your|insert (?:your|here)|provide (?:a brief|details)|"
    r"unsuccessful attempt here|unexpected issues that arose|write (?:one|a short)|"
    r"next transmission|as an ai|as a language model|sample reply|in this scenario|"
    r"outstanding tickets|the ticket update reads|last message from|inbox received|add one specific|"
    r"let me know|feel free|happy to help|(?:any|the) inconvenience|looking forward to|please ensure|"
    r"within the given timeframe|as requested by|signature issue found|employee (?:says|states|signs)|"
    r"address your concern promptly|"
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
    r"your performance|you're under review|you have until|make it so|i(?:'ll| will) (?:assign|reassign))\b", re.I
)
DEADLINE_OR_RESULT = re.compile(
    r"\b(?:by (?:yesterday|tomorrow|last|next|lunchtime|noon|midnight|"
    r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|\d)|"
    r"deadline is|i want it|due (?:at|in|by|now|next|last)|[0-2]?\d:[0-5]\d|"
    r"ticket (?:has been |was |is )?(?:reported|escalated|closed|reopened|assigned)|"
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
# The day-to-day remarks fill the spaces between ticket changes and office disputes.
MANAGER_MOVES = {
    "dismiss": ("Dismiss their explanation in a few words.", ("Unacceptable.", "Spare me.", "That's a long way to say you didn't do it.")),
    "question": ("Ask a pointed question that implies they can't do the job.", (
        "Would you know if you'd done it wrong?", "Who taught you to work like this?", "What part required my involvement?")),
    "tone": ("Find fault with how the employee wrote their message.", (
        "Lose the exclamation mark. Nothing here is good news.", "Your tone suggests you think we're having a discussion.",
        "Is that a question mark or a request for me to do your job?")),
    "credit": ("Take credit for work the employee has filed.", (
        "I presented it as my own. Please stop circulating your draft.", "I've kept your name out of the executive summary.",
        "If anyone asks how it got done, tell them I got involved.")),
    "review": ("Make a cold remark about putting their behavior on record.", (
        "That goes in the review.", "I'll record this as a development need.", "Put your name on the explanation. It will make the review quicker.")),
}
EMPLOYEE_MOVES = {
    "acknowledge": ("Acknowledge the boss in a few deferential words.", ("Understood.", "Of course.", "Right away.")),
    "apologize": ("Make a brief, nervous apology in your own words.", (
        "Sorry.", "I should have asked first.", "I thought I was doing what you asked. My mistake.")),
    "fatigue": ("Let the boss infer that you are exhausted from one concrete detail.", (
        "The building has switched to the overnight lights.", "I've had to put my coat on. The heating went off hours ago.",
        "The cleaner asked if I was here yesterday too. I didn't know what to say.")),
    "permission": ("Ask permission to pause or ask someone for help.", (
        "May I take five minutes?", "Would it be all right to ask someone to check it?", "Do I have permission to call the help desk?")),
}

# Each dispute supplies a shared fact and four alternating beats. The model gets
# the fact and the current beat's intent. The authored line covers rejected drafts.
DISPUTES = (
    ("The employee asked for one day off. Their request is still pending.", "vacation leave day holiday",
     ("question", "Question why they need leave at all.", "A whole day? What are you planning to do with it?"),
     ("explain", "Give a mundane reason for asking for leave.", "The dentist won't see me over the internal chat."),
     ("deny", "Treat an ordinary appointment as proof they lack commitment.", "Schedule it for your own time. Don't use your own time for things that affect your availability."),
     ("permission", "Nervously ask which category to use for the leave.", "Should I withdraw the request or log the tooth under equipment failure?")),
    ("Their salary review was moved to a meeting about cutting costs.", "salary pay raise review",
     ("question", "Ask why they brought their salary into a cost-cutting meeting.", "Why is your salary the only cost you're proposing we increase?"),
     ("explain", "Point out gently what the meeting was originally for.", "The invitation said this was my salary review."),
     ("credit", "Take credit for their compensation remaining unchanged.", "It was. I successfully kept your salary from being discussed."),
     ("acknowledge", "Acknowledge the dismissal in a few words.", "I see.")),
    ("The employee's desk camera shows an empty chair during lunch.", "chair camera lunch desk",
     ("review", "Demand an explanation for the empty chair.", "Why is your chair empty in the eleven-fifty-eight screenshot?"),
     ("explain", "Describe where you eat and why.", "I ate away from the desk, like it said on the wellness poster."),
     ("contradict", "Explain how following the lunch guidance became a fault.", "The poster is about wellbeing. The camera is about evidence."),
     ("permission", "Ask how to handle lunch next time.", "Should I point the camera at the microwave tomorrow?")),
    ("The director deleted a working copy after calling it a duplicate.", "copy backup deleted file",
     ("blame", "Blame the employee for relying on a copy that you deleted.", "Why was your only working copy in a folder I could delete?"),
     ("correct", "Cautiously remind the director why it was in that folder.", "You asked me to keep it where you could find it."),
     ("contradict", "Rewrite your own earlier instruction to avoid blame.", "Finding something and being allowed to touch it are completely different matters."),
     ("apologize", "Take the blame without reporting a ticket result.", "Right. I should have asked you to look at it without opening it.")),
    ("Remote work requires an office access swipe before breakfast.", "home badge swipe remote office",
     ("demand", "Tell them to explain a missing office swipe on a remote day.", "Where's your badge swipe? Working from home doesn't mean disappearing."),
     ("correct", "Point out why you did not swipe into the office.", "I thought the point of working from home was to stay at home."),
     ("contradict", "Deny that the two office instructions conflict.", "Of course. Once you've signed in here, you can stay wherever you like."),
     ("fatigue", "Let the length of the commute speak for itself.", "The only train back leaves at noon.")),
    ("It is Friday evening. The director wants a Sunday call just to check who's reachable.", "sunday weekend phone call",
     ("demand", "Tell them to make themselves available for the weekend call.", "Keep Sunday clear. There may be nothing to discuss, which should make it easy to attend."),
     ("permission", "Nervously ask whether they need to be by the phone all day.", "Is there a time, or should I take the phone into the shower again?"),
     ("review", "Make the employee's whereabouts sound like a performance problem.", "The point of the call is finding out who makes themselves easy to reach."),
     ("acknowledge", "Accept the demand tersely.", "I'll keep it charging.")),
    ("The employee signed yesterday's email with a full stop after their name.", "email signature name full stop",
     ("tone", "Turn punctuation in the employee's email signature into a problem.", "Was the full stop after your name meant to make a point?"),
     ("explain", "Give a very ordinary reason for the punctuation.", "The signature tool adds it. I thought it was automatic."),
     ("review", "Treat the explanation as a second breach of etiquette.", "Blaming the signature tool is worse. It can't defend itself."),
     ("apologize", "Try to apologize without sounding like you're making excuses.", "I didn't mean for the email to sound final.")),
    ("Company training asks staff to improve morale without speaking.", "training morale voice speak",
     ("demand", "Insist that they demonstrate enthusiasm silently in training.", "Your microphone stays off. I still expect you to contribute."),
     ("permission", "Ask whether a quiet way of participating is acceptable.", "Would it count if I used the little clapping icon?"),
     ("deny", "Reject that attempt as embarrassing overenthusiasm.", "Absolutely not. It sends everyone a notification."),
     ("acknowledge", "Acknowledge tersely that no participation is acceptable.", "Of course.")),
)

SHORT_REPLIES = {
    "explorer": {"no", "unacceptable", "again", "explain", "fix it", "spare me", "not my problem", "fine", "absolutely not"},
    "system": {"understood", "of course", "immediately", "sorry", "right away", "i see", "yes", "noted"},
}


@dataclass(frozen=True)
class Decision:
    action: str
    number: int
    work: int
    due: int
    line: str
    fallback: str
    move: str
    instruction: str
    notice: str = ""
    external: str = ""
    pending: str = ""
    dispute: int = -1
    beat: int = 0
    next_dispute: int = 7


def wording(text):
    return re.findall(r"[a-z]+(?:'[a-z]+)?|\d+", text.casefold().replace("’", "'"))


def shapes(text):
    words = wording(text)
    plain = " ".join(words)
    if len(words) < 5:
        return {plain}
    patterns = {
        "apology": r"^(?:i'm sorry|i am sorry|sorry|i apologize)\b",
        "progress": r"\b(?:i'm|i am) still working on\b",
        "escalation": r"\bi should have flagged this sooner\b",
        "deadline": r"\bi want it\b",
    }
    ending = re.sub(r"\b(?:last friday|yesterday|before lunch|in eight minutes)\b", "deadline", plain)
    return {plain, "start " + " ".join(words[:4]), "end " + " ".join(ending.split()[-4:])} | {
        key for key, pattern in patterns.items() if re.search(pattern, plain)
    }


def repeated(text, recent):
    shape = shapes(text)
    old_shapes = [shapes(old) for old in recent]
    exact = " ".join(wording(text))
    return any(exact in old for old in old_shapes) or any(
        sum(key in old for old in old_shapes) >= 2 for key in shape
    )


def deadline_message(order, due, rng, recent):
    phrase = DEADLINES[due][0]
    deadline = deadline_name(phrase)
    options = (
        f"{order} Deadline: {deadline}.",
        f"{deadline[0].upper() + deadline[1:]}. That's the deadline. {order}",
        f"{order} You'll have to send it {phrase}.",
        f"{order} It belongs on my desk {phrase}.",
        f"Put this in your calendar for {deadline}. {order}",
        f"{order} I want it {phrase}.",
    )
    return rng.choice([line for line in options if not repeated(line, recent)] or options)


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
    dispute: int = -1
    beat: int = 0
    next_dispute: int = 7
    recent_moves: list[str] = field(default_factory=list)

    def restore(self, state):
        if not valid_office_state(state):
            return
        super().restore(state)
        for key in ("work", "due", "filed", "open_tasks", "overdue", "last_notice", "notice_turn", "stalled",
                    "pending_notice", "dispute", "beat", "next_dispute", "recent_moves"):
            setattr(self, key, state.get(key, getattr(self, key)))

    def snapshot(self):
        return {**super().snapshot(), "schema": 1,
                **{key: getattr(self, key) for key in ("work", "due", "filed", "open_tasks", "overdue",
                                                       "last_notice", "pending_notice", "notice_turn", "stalled",
                                                       "dispute", "beat", "next_dispute", "recent_moves")}}

    def prepare(self, role, turn, cue, recent=(), seed=""):
        rng = random.Random(f"{seed}:{turn}")
        manager = role == "explorer"
        cue = cue if cue != self.last_notice else ""
        waiting = self.pending_notice or cue
        active_dispute = self.dispute >= 0 and self.beat < 4
        notice = waiting if not active_dispute and turn - self.notice_turn >= 3 else ""
        pending = (cue if cue != notice else "") if notice else waiting
        external = notice or (self.last_notice if turn - self.notice_turn == 1 else "")
        notification = next((replies for word, *replies in NOTICE_REPLY if word in external.casefold()), None)
        dispute, beat, next_dispute = self.dispute, self.beat, self.next_dispute

        action, number, work, due = "progress", self.ticket, max(0, self.work), self.due
        line = ""
        if not active_dispute and manager and not external and turn >= next_dispute and self.work >= 0:
            dispute = rng.choice([index for index in range(len(DISPUTES)) if index != self.dispute])
            beat, next_dispute, active_dispute = 0, turn + rng.choice((8, 10, 12)), True
        if active_dispute:
            move, instruction, fallback = DISPUTES[dispute][beat + 2]
            beat += 1
        elif manager and (self.work < 0 or turn == 3 or not notification and rng.random() < 0.42):
            revise = self.work >= 0 and (turn == 3 or rng.random() < (0.64 if self.filed else 0.33))
            duplicate = self.work >= 0 and not revise and not self.filed and rng.random() < 0.19
            if not (revise or duplicate) and self.work >= 0:
                work = rng.choice([index for index in range(len(WORK)) if index != self.work])
            subject, first, revision, _ = WORK[work]
            due = 0 if self.work < 0 else rng.choice([index for index in range(len(DEADLINES)) if index != self.due])
            number = self.ticket if revise else min(MAX_TASKS, self.ticket + 1)
            action = ("reopen" if self.filed else "revise") if revise else "assign"
            move = "deadline" if revise else "assign"
            order = f"File a second copy of the {subject} under HR review." if duplicate else revision if revise else first
            line = deadline_message(order, due, rng, recent)
            if revise and not notice and (turn == 3 or turn - self.notice_turn >= 7 and rng.random() < 0.6):
                old, changed = (deadline_name(DEADLINES[key][0]) for key in (self.due, due))
                notice = f"[TICKET {number:04d}] Deadline changed from {old} to {changed}."
            fallback = ""
            instruction = "Make one cold observation about the ticket. Leave the assignment and deadline to the ticket system."
        elif notification:
            move = "notice"
            fallback = notification[0 if manager else 1]
            instruction = "React to the notification in your own voice."
        elif not manager and not self.filed and self.work >= 0 and (turn == 2 or rng.random() < 0.29):
            subject = WORK[work][0]
            action, move = "file", "file"
            line = rng.choice((f"I've filed the {subject}.", f"The {subject} is in the shared folder.",
                               f"You have the {subject} now.", f"That's the {subject} sent through."))
            fallback = ""
            instruction = "Mention one concrete difficulty with the ticket. Leave the status to the ticket system."
        else:
            moves = dict(MANAGER_MOVES if manager else EMPLOYEE_MOVES)
            if manager and not self.filed:
                del moves["credit"]
            if manager and self.filed:
                moves["criticize"] = ("Punish them for how they finished the work.", FILED_CRITICISM)
            if not manager and not self.filed and self.work >= 0:
                _, _, _, snag = WORK[work]
                moves["complication"] = ("Explain a concrete obstacle with the current ticket.", (snag, FOLLOW_UP[work]))
                moves["status"] = ("Say where the current ticket stands without giving a filing or deadline.", (
                    "I'm at the same point as when you last asked.", "The current version is still with me.",
                    "It's open in front of me now."))
            choices = list(moves)
            move = rng.choices(choices, [1 / (1 + 4 * self.recent_moves.count(key)) for key in choices])[0]
            instruction, lines = moves[move]
            fallback = rng.choice([text for text in lines if not repeated(text, recent)] or lines)
        return Decision(action, number, work, due, line, fallback, move, instruction, notice,
                        external, pending, dispute, beat, next_dispute)

    def brief(self, decision, previous, recent=()):
        subject = WORK[decision.work][0]
        details = []
        if decision.dispute >= 0 and 1 <= decision.beat <= 4 and self.beat != decision.beat:
            details.append(DISPUTES[decision.dispute][0])
        elif decision.external:
            details.append(f"Notification: {decision.external}")
        else:
            status = "filed" if self.filed and decision.work == self.work else "open"
            details.append(f"Current ticket: {subject}, {status}.")
            if decision.move in ("complication", "file"):
                details.append(f"One known obstacle: {WORK[decision.work][3]}")
        if previous and decision.move in ("dismiss", "tone", "acknowledge", "correct", "deny"):
            details.append("Previous chat: " + previous.partition(". ")[0][:110])
        if sum("apology" in shapes(text) for text in recent) >= 2:
            details.append("Open in a different way from an apology.")
        if decision.move in ("dismiss", "acknowledge", "apologize"):
            length = "Use a few words with punctuation."
        elif decision.move in ("explain", "fatigue", "review"):
            length = "One to three short sentences."
        else:
            length = "One or two short sentences."
        return "\n".join((*details, decision.instruction, length))

    def issue(self, value, role, decision, recent=()):
        raw = clean(value).strip()
        if not raw or PLACEHOLDER.search(raw) or re.search(r"\b(?:current ticket:|previous chat:|one known obstacle:|notification:)\s*", raw, re.I):
            return "", "placeholder or speaker label"
        short = " ".join(wording(raw))
        if short in SHORT_REPLIES[role] and re.fullmatch(r"[\w '’]+[.!?]?", raw):
            finished = raw if raw[-1] in ".!?" else raw + "."
        else:
            finished = complete_sentences(" ".join(raw.split()))
        limit = 230 if decision.move in ("explain", "fatigue", "review") else 155
        if not finished or len(finished) > limit:
            return "", "unfinished or overlong message"
        line = finished.replace("’", "'")
        if role == "explorer" and MANAGER_WRONG.search(line):
            return "", "manager lost role"
        if role == "system" and EMPLOYEE_WRONG.search(line):
            return "", "employee lost role"
        if DEADLINE_OR_RESULT.search(line) or (decision.line and wording(line) == wording(decision.line)):
            return "", "invented ticket result or deadline"
        if repeated(line, recent):
            return "", "repeated office structure"
        words = set(wording(line))
        if role == "explorer" and decision.move in ("tone", "review", "blame", "contradict") and not words.intersection({"you", "your", "you've", "you're", "you'd", "you'll"}):
            return "", "talking about the clerk"
        if decision.move in ("dismiss", "acknowledge") and len(wording(line)) > 7:
            return "", "missed short reply"
        if decision.move == "question" and not line.endswith("?"):
            return "", "missed question"
        if decision.line and role == "explorer" and WORK[decision.work][0] not in line.casefold():
            return "", "generic ticket reaction"
        if decision.move == "notice":
            terms = {word for word in wording(decision.external) if len(word) >= 5 and word not in {"requires", "forwarded", "submitted"}}
        elif decision.dispute >= 0 and self.beat != decision.beat:
            terms = set(DISPUTES[decision.dispute][1].split())
        else:
            terms = set()
        if terms and decision.move not in ("acknowledge", "apologize") and not terms.intersection(words):
            return "", "lost workplace situation"
        return finished, ""

    def apply(self, decision, reply, turn, structural_repeat):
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
        self.dispute, self.beat, self.next_dispute = decision.dispute, decision.beat, decision.next_dispute
        self.recent_moves = (self.recent_moves + [decision.move])[-10:]
        self.stalled = min(4, self.stalled + 1) if structural_repeat else 0
        parts = (reply or decision.fallback, decision.line) if decision.move != "file" else (decision.line, reply)
        return " ".join(filter(None, parts))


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
    moves = state.get("recent_moves", [])
    for key, default, low, high in (("dispute", -1, -1, len(DISPUTES) - 1), ("beat", 0, 0, 4),
                                     ("next_dispute", 7, 0, 10**12)):
        value = state.get(key, default)
        if type(value) is not int or not low <= value <= high:
            return False
    if state.get("beat", 0) and state.get("dispute", -1) == -1:
        return False
    return (type(state.get("filed")) is bool and state["overdue"] <= state["open_tasks"]
            and isinstance(tasks, list) and len(tasks) <= 8 and all(bounded_text(task, 120) for task in tasks)
            and isinstance(moves, list) and len(moves) <= 10 and all(bounded_text(move, 24) for move in moves)
            and (state.get("last_notice") == "" or valid_notice(state.get("last_notice")))
            and (state.get("pending_notice", "") == "" or valid_notice(state.get("pending_notice"))))


def valid_notice(value):
    return bounded_text(value, 160) and bool(re.match(r"^\[(?:HR|CALENDAR|PAYROLL|COMPLIANCE|TICKET \d{4,10})\] ", value))


def valid_office(scene, state):
    if not isinstance(scene, dict) or not valid_office_state(state):
        return False
    return (all(type(scene.get(key)) is int and scene[key] == state[key] for key in ("open_tasks", "overdue"))
            and (scene.get("notice") == "" or valid_notice(scene.get("notice"))))
