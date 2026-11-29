"""Two improvisers sharing a short, model-authored adventure transcript."""

import random
import re
import time
from collections import Counter, deque
from difflib import SequenceMatcher

from .backend import ModelMissing
from .engine import ROLE_BREAK, degenerate, fingerprint, read_segment
from .text import SENTENCE_END, clean, inline

EXTRA_SPEAKER = re.compile(r"(?im)^\s*(?:>|(?:player|narrator|game master|assistant|user)\s*[:>])")
COMMAND_LABEL = re.compile(r"(?i)^(?:command|action)\s*(?:\d+\s*[-:]|:)\s*")
TARGET_FILLER = set("the and into with from your that this then over under for you are but out not was its "
                    "all had has her his him can now any one what when there about some like more seems "
                    "seem will have upon each yourself around through until before after something".split())


def quest_reply(text, role, capped, recent, peer):
    if role == "explorer":
        lines = text.strip().splitlines()
        text = inline(lines[0]) if lines else ""
        end = SENTENCE_END.search(text)
        if end:
            text = text[:end.end()]
        elif ((capped and len(lines) < 2)
              or (len(lines) > 1 and not (text.startswith(">") or text.isupper()))):
            return "", "unfinished or multiline action"
        text = COMMAND_LABEL.sub("", text.lstrip("> ")).strip("\"“”").rstrip(".")
        if not text or len(text) > 120:
            return "", "invalid action length"
        text = text.upper()
    if EXTRA_SPEAKER.search(text) or ROLE_BREAK.search(text):
        return "", "extra speaker or backstage text"
    if issue := degenerate(text, recent, peer):
        return "", issue
    if role == "explorer":
        key = fingerprint(text)
        for old in recent:
            prior = fingerprint(old)
            if len(key.split()) >= 3 and SequenceMatcher(None, key, prior).ratio() >= 0.88:
                return "", "repeated action"
    return text, ""


def target_words(line):
    return {word for word in fingerprint(line).split() if len(word) >= 3 and word.isalpha()} - TARGET_FILLER


def fixation(records):
    actions = [row["text"] for row in records if row["role"] == "explorer"][-3:]
    scenes = [row["text"] for row in records if row["role"] == "system"][-4:]
    if len(actions) == 3 and set.intersection(*(target_words(line) for line in actions)):
        return "repeated target"
    if len(scenes) == 4:
        openings = Counter(tuple(fingerprint(line).split()[:4]) for line in scenes)
        if any(len(words) == 4 and count >= 3 for words, count in openings.items()):
            return "repeated narration opening"
        scenery = Counter(word for line in scenes for word in target_words(line))
        if sum(count >= 3 for count in scenery.values()) >= 2:
            return "scene fixation"
    return ""


class Quest:
    def __init__(self, theme, settings, session, retained):
        self.theme, self.settings, self.session = theme, settings, session
        self.records = deque(maxlen=8)
        self.recent = {role: deque(maxlen=6) for role in ("explorer", "system")}
        for record in retained:
            self.accept(record)

    def accept(self, record):
        if record.get("reset_history"):
            while len(self.records) > 2:
                self.records.popleft()
        self.records.append(record)
        self.recent[record["role"]].append(clean(record["text"]))

    def messages(self, role, turn, retries, retuned):
        prompt = getattr(self.theme, f"{role}_prompt")
        if not self.records or retuned:
            rng = random.Random(f"{self.session}/{turn}/{retries}")
            ideas = " / ".join(rng.sample(self.theme.mutations, min(2, len(self.theme.mutations))))
        if retuned:
            prompt += f" Break the current pattern. Optional inspiration: {ideas}."
        messages = [{"role": "system", "content": prompt}]
        if not self.records:
            return messages + [{"role": "user", "content": f"{self.theme.seed} Build the opening scene around {ideas}."}]
        size = min(self.settings.history_chars, 2 * (self.settings.context - self.settings.tokens - 64))
        limit = 2 if retuned else max(2, 2 * self.settings.history_pairs + 1)
        if self.settings.format == "chat" and role == "explorer":
            limit = 1
        history = []
        for row in reversed(list(self.records)[-limit:]):
            text = clean(row["text"])[:min(700, max(0, size))]
            if not text:
                break
            history.append({"role": "assistant" if row["role"] == role else "user", "content": text})
            size -= len(text) + 24
        history.reverse()
        if not history:
            return messages + [{"role": "user", "content": self.theme.seed}]
        if self.settings.format == "chat" and role == "explorer":
            history[-1]["content"] += "\n\nYour next command in uppercase:"
        return messages + history


def quest_live(theme, settings, backend, archive, view, session, turns, retained, deadline):
    quest = Quest(theme, settings, session, retained)
    last = quest.records[-1] if quest.records else {}
    turn = last.get("turn", 0)
    start = time.monotonic() - last.get("elapsed", 0)
    end = turn + turns if turns else float("inf")
    last_retune = max((row["turn"] for row in retained if row.get("reset_history")), default=0)
    while turn < end and time.monotonic() < deadline:
        role = "system" if turn % 2 == 0 else "explorer"
        peer = "explorer" if role == "system" else "system"
        labels = getattr(theme, peer), getattr(theme, role)
        reason = "manual" if view.take_fracture() else ""
        if not reason and settings.rot_enabled and turn - last_retune >= max(4, settings.rot_cooldown):
            reason = fixation(quest.records)
        diagnostics = Counter()
        retries = failures = 0
        while time.monotonic() < deadline:
            if retries >= 2 and settings.rot_enabled and not reason:
                reason = "rejected turns"
            if view.take_fracture():
                reason = "manual"
            messages = quest.messages(role, turn + 1, retries, reason)
            began = time.monotonic()
            scene = {"format": theme.presentation}
            view.begin(role, labels[1], "", scene)
            finish = theme.protects_sentences(role)
            event, draft = read_segment(backend, view, messages, labels, min(retries, 4),
                                        role=role, finish_sentences=finish,
                                        preview=view.target if role == "system" else None)
            ended = time.monotonic()
            idle = (ended - began) * (1 / settings.duty_cycle - 1)
            if event == "missing":
                raise ModelMissing(draft)
            if event == "error":
                failures += 1
                if backend.private and failures % 3 == 0:
                    backend.close()
                issue = "carrier lost"
            elif event == "rejected":
                failures = 0
                issue = draft
            else:
                failures = 0
                text, issue = quest_reply(draft, role, backend.output_limited, quest.recent[role],
                                          messages[-1]["content"])
            if not issue:
                break
            diagnostics[issue] += 1
            retries += 1
            view.cancel(issue.upper(), draft if event == "error" else "")
            delay = min(12, retries * 0.7) if not failures else min(30, 2 ** min(failures - 1, 5))
            view.wait(max(0, min(max(delay, idle), deadline - ended)))
        else:
            return
        turn += 1
        if reason:
            diagnostics[f"retuned: {reason}"] += 1
            last_retune = turn
        if event == "trimmed":
            diagnostics["trimmed cutoff"] += 1
        diagnostics["model action" if role == "explorer" else "model narration"] = 1
        diagnostics["regeneration attempts"] = retries
        record = {
            "version": 1, "id": session, "turn": turn, "theme": theme.snapshot(), "model": settings.model,
            "role": role, "label": labels[1], "input": messages[-1]["content"], "text": text, "cue": "",
            "started": round(began - start, 3), "elapsed": round(ended - start, 3),
            "reset_history": bool(reason), **scene, "metrics": backend.stats, "diagnostics": dict(diagnostics),
            "presentation": {"observe": settings.mode == "observe", "typing_ms": settings.typing_ms,
                             "glitch_chance": settings.glitch_chance},
        }
        archive.append(record)
        quest.accept(record)
        view.target(text)
        view.drain()
        view.commit(record)
        if turn < end:
            view.wait(max(0, min(ended + max(settings.pause, idle), deadline) - time.monotonic()))
