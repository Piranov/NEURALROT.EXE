import queue
import random
import re
import threading
import time
from collections import Counter, deque
from contextlib import closing
from math import ceil

from .backend import BackendError, MAX_REPLY, ModelMissing
from .text import clean

ROLES = ("explorer", "system")
WORDS = re.compile(r"\w+")
DIGITS = re.compile(r"\d+")
ROLE_BREAK = re.compile(r"(?im)^\s*(?:as an ai\b|(?:okay,?\s+)?let me (?:think|try to figure)|(?:hmm,?\s+)?the user (?:is|wants|has just)\b)")
ASSISTANT_PHRASES = (
    "happy to help", "feel free to reach out", "how i can assist", "let me know how i can help",
    "what s on your mind", "help with any questions ideas or tasks", "provide more context or clarify",
)


def fingerprint(text):
    return " ".join(WORDS.findall(text.casefold()))


def trigrams(words):
    return list(zip(words, words[1:], words[2:]))


def degenerate(text, history, peer):
    key = fingerprint(text)
    if not key:
        return "empty transmission"
    if key in {"ok", "okay", "i m ready", "okay i m ready", "ready", "let s begin",
               "okay let s begin", "okay i m ready let s begin"}:
        return "no payload"
    if ROLE_BREAK.search(text) or sum(phrase in key for phrase in ASSISTANT_PHRASES) >= 2:
        return "lost framing"
    if key == fingerprint(peer) or any(key == fingerprint(old) for old in history):
        return "echo detected"
    words = key.split()
    if 5 <= len(words) <= 24 and DIGITS.search(key):
        pattern = DIGITS.sub("#", key)
        if sum(DIGITS.sub("#", fingerprint(old)) == pattern for old in history) >= 3:
            return "numbered loop detected"
    if len(words) >= 18:
        phrases = trigrams(words)
        unique = set(phrases)
        if len(unique) / len(phrases) < 0.55 or Counter(words).most_common(1)[0][1] > len(words) * 0.48:
            return "loop detected"
        for previous in history:
            old = set(trigrams(fingerprint(previous).split()))
            if len(unique & old) / len(unique | old) > 0.8:
                return "echo detected"
    if re.search(r"([a-z0-9]{1,5})\1{7,}", text, re.I) and len(key) < 80:
        return "stuck symbol"
    return ""


class Dialogue:
    def __init__(self, theme, settings):
        self.theme, self.settings = theme, settings
        self.history = {role: deque(maxlen=settings.history_pairs) for role in ROLES}
        self.recent = {role: deque(maxlen=6) for role in ROLES}
        self.last = theme.seed
        self.turn = 0
        self.elapsed = 0

    @property
    def role(self):
        return ROLES[self.turn % 2]

    def messages(self, cue, rejected=0):
        prompt = getattr(self.theme, self.role + "_prompt")
        # Bound the recent dialogue independently for each entity. Leave room
        # in the context window for role markers and completion tokens.
        limit = min(self.settings.history_chars, max(600, (self.settings.context - self.settings.tokens - 128) * 2))
        current = self.last[-(limit // 2):]
        if cue:
            current = f"[{self.theme.signal}: {cue}]\n{current}"
        if self.settings.format == "chat":
            speaker = getattr(self.theme, self.role)
            instruction = "Type the next command or message." if self.role == "explorer" else "Print the terminal's response."
            current = f"{current}\n\n{speaker}, {instruction}"
        budget = limit - len(current)
        selected = []
        for inbound, reply in reversed(self.history[self.role]):
            budget -= len(inbound) + len(reply)
            if budget < 0:
                break
            selected.append((inbound, reply))
        messages = [{"role": "system", "content": prompt}]
        example = getattr(self.theme, self.role + "_example")
        if example and rejected < 3 and (not selected or self.settings.format == "chat"):
            messages.extend(({"role": "user", "content": example[0]}, {"role": "assistant", "content": example[1]}))
        for inbound, reply in reversed(selected):
            messages.extend(({"role": "user", "content": inbound}, {"role": "assistant", "content": reply}))
        messages.append({"role": "user", "content": current})
        return messages

    def accept(self, record):
        role = record["role"]
        if record.get("reset_history"):
            self.history[role].clear()
        self.last = clean(record["text"])
        self.history[role].append((clean(record["input"]), self.last))
        self.recent[role].append(self.last)
        self.turn = record["turn"]
        self.elapsed = record["elapsed"]


def generation(backend, messages, role, labels, rejected):
    """One producer per turn. A bounded mailbox applies backpressure."""
    inbox = queue.Queue(maxsize=32)
    stopped = threading.Event()

    def post(event):
        while not stopped.is_set():
            try:
                inbox.put(event, timeout=0.1)
                return True
            except queue.Full:
                pass
        return False

    def run():
        try:
            backend.ready()
            raw = ""
            with closing(backend.respond(messages, role, labels, rejected)) as stream:
                for fragment in stream:
                    raw += fragment[: MAX_REPLY - len(raw)]
                    if not post(("text", clean(raw))):
                        return
                    if len(raw) >= MAX_REPLY:
                        break
            post(("done", clean(raw).strip()))
        except ModelMissing as error:
            post(("missing", str(error)))
        except (BackendError, OSError) as error:
            post(("error", str(error)))

    worker = threading.Thread(target=run, name="ollama-stream", daemon=True)
    worker.start()
    return inbox, stopped, worker


def live(backend, dialogue, archive, view, session, turns):
    settings, theme = dialogue.settings, dialogue.theme
    start = time.monotonic() - dialogue.elapsed
    end = dialogue.turn + turns if turns else None
    failures = rejected = 0
    cue = ""
    while end is None or dialogue.turn < end:
        if not cue and settings.mutation_every and dialogue.turn and dialogue.turn % settings.mutation_every == 0:
            cue = random.choice(theme.mutations)
        messages = dialogue.messages(cue, rejected)
        role = dialogue.role
        label = getattr(theme, role)
        peer = getattr(theme, ROLES[(dialogue.turn + 1) % 2])

        began = time.monotonic()
        view.begin(role, label, cue)
        backend.start()
        inbox, stopped, worker = generation(backend, messages, role, (peer, label), rejected)
        try:
            event = "text"
            while True:
                view.pump(0.035)
                for _ in range(inbox.maxsize):
                    try:
                        event, value = inbox.get_nowait()
                    except queue.Empty:
                        break
                    if event != "text":
                        break
                    view.target(value)
                if event != "text":
                    break
        finally:
            stopped.set()
        worker.join()
        ended = time.monotonic()
        idle = (ended - began) * (1 / settings.duty_cycle - 1)
        if event == "missing":
            remedy = (f"run neuralrot --pull --model {settings.model}" if not settings.endpoint
                      else "install the model on the configured loopback backend")
            raise ValueError(f"{value}; {remedy}")
        if event == "error":
            failures += 1
            delay = max(idle, min(30, 2 ** min(failures - 1, 5)))
            if backend.private and failures % 3 == 0:
                backend.close()
            view.cancel(f"CARRIER LOST / retry in {ceil(delay)}s", value)
            view.wait(delay)
            continue
        failures = 0
        issue = degenerate(value, dialogue.recent[role], dialogue.last)
        if issue:
            rejected += 1
            if rejected >= 2:
                dialogue.history[role].clear()
                cue = random.choice([mutation for mutation in theme.mutations if mutation != cue] or theme.mutations)
            delay = min(12, 0.7 * rejected)
            view.cancel(issue.upper(), "retuning")
            view.wait(max(delay, idle))
            continue
        reset_history = rejected >= 2
        rejected = 0
        record = {
            "version": 1, "id": session, "turn": dialogue.turn + 1,
            "theme": theme.snapshot(), "model": settings.model,
            "role": role, "input": messages[-1]["content"], "text": value, "cue": cue,
            "started": round(began - start, 3), "elapsed": round(ended - start, 3),
            "reset_history": reset_history,
            "presentation": {"observe": settings.mode == "observe", "typing_ms": settings.typing_ms,
                             "glitch_chance": settings.glitch_chance},
        }
        archive.append(record)
        dialogue.accept(record)
        view.target(value)
        view.drain()
        view.commit(record)
        cue = ""
        if end is None or dialogue.turn < end:
            view.wait(max(0, ended + max(settings.pause, idle) - time.monotonic()))
