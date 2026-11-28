"""Ticket state and workplace notices for the Ninefold Systems messenger."""

import random
import re
from dataclasses import dataclass, field

from .text import bounded_text, clean

MAX_TASKS = 10**9
# Subject, assignment scope, revised scope. These are ledger facts.
WORK = (
    ("report", "one slide summarizing a 400-page report", "full appendix on the same slide"),
    ("calendar", "three mandatory meetings booked at 09:00", "in-person attendance at all three"),
    ("budget", "140 percent cut to the department budget", "restored salaries with the same savings"),
    ("retrospective", "retrospective for a project starting next week", "lessons learned before launch"),
    ("database", "company database exported to PowerPoint", "searchable slides with the database offline"),
    ("printer", "performance review for the office printer", "promotion and coverage for its old duties"),
    ("process notes", "inventory of undocumented processes", "numbering preserved after deletions"),
    ("meeting list", "meeting to reduce the number of meetings", "daily tracker meeting"),
    ("spreadsheet", "reconciliation of conflicting finance totals", "both totals on the same line"),
    ("survey", "anonymous survey with mandatory signatures", "full roster under the anonymity checkbox"),
    ("induction", "training for the employee's replacement in both jobs", "second induction after an internal transfer"),
    ("handover", "handover for requested holiday", "same employee assigned to cover the holiday"),
)
DEADLINES = (
    ("at 03:42 yesterday", True), ("before lunch", False), ("yesterday", True),
    ("in eight minutes", False), ("last Friday", True), ("before this meeting ends", False),
    ("before you received it", True), ("at 06:00 Sunday", False),
)
SPEAKER = re.compile(r"^[ \t]*\*{0,2}(DIR-004|EMP-819|(?:the )?(?:manager|director|boss|employee|clerk))"
                     r"\*{0,2}[ \t]*[:>]\*{0,2}[ \t]*", re.I | re.M)
MANAGER_NAMES = {"dir-004", "manager", "director", "boss"}
BACKSTAGE = re.compile(r"(?im)^\s*(?:office update|private chat|workplace record)\s*:|"
                       r"^\s*(?:as (?:an ai|a language model)\b|=== (?:I/O LOG|Prompt) ===|"
                       r"(?:i (?:apologize|am sorry)|sorry),?\s+but i (?:can(?:not|'t)|am unable to) "
                       r"(?:assist|help)(?: with (?:that|this) request)?[.!]?$)|"
                       r"\b(?:cannot|can't|am unable to) (?:continue|engage in|respond to) "
                       r"(?:this|that|your|the) (?:conversation|request)[^\n]{0,80}\b(?:guidelines|policy)\b|"
                       r"^\s*(?:you can continue from (?:here|there)\b|your (?:boss|employee) just texted:)|"
                       r"^\s*\*\s*(?:you|the (?:boss|manager|director|employee|clerk))\b|"
                       r"""[\"”][ \t]*,?[ \t]+(?:i|you|the boss|the employee) (?:reply|respond)\b|"""
                       r"""^\s*(?:i|you) [^\n]{1,80}\bto (?:reply|respond):\s*[\"“]|"""
                       r"\[\s*(?:(?:insert|write|include|add|no response)\b|"
                       r"(?:boss|manager|director|employee|clerk)(?:['’]s name)?\s*\])")


@dataclass(frozen=True)
class Decision:
    action: str
    number: int
    work: int
    due: int
    notice: str = ""
    pending: str = ""
    scope: str = ""


def office_reply(value, role, peer):
    value = clean(value).strip()
    if speaker := SPEAKER.match(value):
        manager = speaker[1].casefold().removeprefix("the ") in MANAGER_NAMES
        if manager != (role == "explorer"):
            return "", "wrong office speaker"
        value = value[speaker.end():].strip()
    if SPEAKER.search(value) or BACKSTAGE.search(value) or valid_notice(value.split("\n", 1)[0]):
        return "", "office framing leak"
    if not any(char.isalnum() for char in value) and value not in {"…", "...", "?"}:
        return "", "empty office message"
    if len(value.split()) >= 5 and value.casefold() == peer.casefold():
        return "", "office peer echo"
    return value, ""


@dataclass
class OfficeLedger:
    tasks: list[str] = field(default_factory=list)
    ticket: int = 0
    work: int = -1
    due: int = 0
    filed: bool = False
    open_tasks: int = 0
    overdue: int = 0
    last_notice: str = ""
    pending_notice: str = ""
    notice_turn: int = 0

    def restore(self, state):
        if valid_office_state(state):
            self.tasks = list(state["tasks"])
            self.ticket = state["ticket"]
            for key in ("work", "due", "filed", "open_tasks", "overdue", "last_notice", "notice_turn", "pending_notice"):
                setattr(self, key, state.get(key, getattr(self, key)))

    def snapshot(self):
        return {"schema": 1, "tasks": self.tasks, "ticket": self.ticket,
                **{key: getattr(self, key) for key in ("work", "due", "filed", "open_tasks", "overdue",
                                                       "last_notice", "pending_notice", "notice_turn")}}

    def prepare(self, role, turn, cue, seed="", *, retune=False):
        rng = random.Random(f"{seed}:{turn}")
        cue = cue if retune or cue != self.last_notice else ""
        waiting = self.pending_notice or cue
        if retune and cue:
            notice = cue
        else:
            notice = waiting if turn - self.notice_turn >= 3 else ""
        pending = waiting if waiting != notice else ""
        if not pending and cue != notice:
            pending = cue
        if notice:
            return Decision("progress", self.ticket, self.work, self.due, notice, pending)
        manager = role == "explorer"
        if self.work < 0 or (manager and rng.random() < 0.13):
            revise = self.work >= 0 and rng.random() < 0.55
            work = self.work if revise else (0 if self.work < 0 else rng.choice(
                [index for index in range(len(WORK)) if index != self.work]))
            due = 0 if self.work < 0 else rng.choice([index for index in range(len(DEADLINES)) if index != self.due])
            action = ("reopen" if self.filed else "revise") if revise else "assign"
            number = self.ticket if revise else min(MAX_TASKS, self.ticket + 1)
            subject, initial, revised = WORK[work]
            deadline = DEADLINES[due][0]
            notice = f"[TICKET {number:04d}] {subject} / due {deadline}."
            return Decision(action, number, work, due, notice, pending, revised if revise else initial)
        if not manager and not self.filed and rng.random() < 0.20:
            notice = f"[TICKET {self.ticket:04d}] {WORK[self.work][0]} / FILED."
            return Decision("file", self.ticket, self.work, self.due, notice, pending)
        return Decision("progress", self.ticket, self.work, self.due, pending=pending)

    def brief(self, decision):
        if decision.scope:
            return f"{decision.notice} Scope: {decision.scope}."
        return decision.notice

    def apply(self, decision, turn):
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
        if decision.notice and decision.action == "progress":
            self.last_notice, self.notice_turn = decision.notice, turn
        self.pending_notice = decision.pending


def valid_office_state(state):
    if not isinstance(state, dict) or type(state.get("schema")) is not int or state["schema"] != 1:
        return False
    for key, low, high in (("ticket", 0, MAX_TASKS), ("work", -1, len(WORK) - 1), ("due", 0, len(DEADLINES) - 1),
                           ("open_tasks", 0, MAX_TASKS), ("overdue", 0, MAX_TASKS), ("notice_turn", 0, 10**12)):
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
