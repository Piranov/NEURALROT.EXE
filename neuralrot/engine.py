import json
import queue
import random
import re
import threading
import time
from collections import Counter, deque
from contextlib import closing
from math import ceil

from .art import plate
from .backend import BackendError, MAX_REPLY, ModelMissing
from .office import OfficeLedger, office_reply, valid_notice
from .protocol import FORMATS
from .rot import RotEngine
from .settings import WINDOWS
from .text import clean, complete_sentences, seal_signatures, text_art
from .worlds import make_world

ROLES = ("explorer", "system")
WORDS = re.compile(r"\w+")
DIGITS = re.compile(r"\d+")
ROLE_BREAK = re.compile(
    r"(?im)^\s*(?:as an ai\b|(?:i(?:'m| am) sorry,? (?:but )?)(?:as an ai\b|i (?:can(?:not|'t)|am unable to) assist)|"
    r"(?:okay,?\s+)?let me (?:think|try to figure)|(?:hmm,?\s+)?the user (?:is|wants|has just)\b|"
    r"\[(?:transmit|produce|write|print|emit) (?:an?(?:other)? |one |the next ))"
)
FRAME_ECHO = re.compile(r"(?im)^\s*\(?Next transmission(?::[^\n]*)?\)?[ \t]*(?:\n|$)")
INTERNAL_HEADER = re.compile(
    r"(?im)^\s*(?:(?:plate on this channel|recovered from the previous feed|"
    r"private cached memories|outstanding tickets):|toy console, current directory\b)"
)
ASSISTANT_REFUSAL = re.compile(
    r"(?im)^\s*(?:i(?:'m| am) sorry[,\s]+(?:but\s+)?)?"
    r"i (?:can(?:not|'t)|will not|am unable to) [^\n]*"
    r"(?:community guidelines|ethical standards|content policy|inappropriate requests?)\b"
)
ART_REFUSAL = re.compile(
    r"(?is)^\s*(?:i(?:'m| am) sorry[,!. ]*|i apologize[,!. ]*)?"
    r"(?:but\s+)?i (?:can(?:not|'t)|(?:am|'m) (?:not able|unable) to)\b"
    r"[^\n]{0,28}\b(?:draw|create|generate|interpret|produce|render)\b"
    r"[^\n]{0,130}\b(?:ascii|unicode|artwork|art|symbols|images?)\b"
)
ASSISTANT_PHRASES = (
    "happy to help", "feel free to reach out", "how i can assist", "let me know how i can help",
    "what s on your mind", "help with any questions ideas or tasks", "provide more context or clarify",
    "if you need help", "happy to assist", "please provide more details", "follow up on your request",
)


def fingerprint(text):
    return " ".join(WORDS.findall(text.casefold()))


def trigrams(words):
    return list(zip(words, words[1:], words[2:]))


def instruction_spans(text):
    words = fingerprint(text).split()
    return {tuple(words[i:i + 8]) for i in range(len(words) - 7)}


def framing_issue(text, instructions):
    if ASSISTANT_REFUSAL.search(text) or text.strip().casefold() == "[no response]":
        return "assistant reply"
    if INTERNAL_HEADER.search(text) or instruction_spans(text) & instructions:
        return "prompt echo"
    return ""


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
        previous_wire = set(trigrams(fingerprint(peer).split()))
        if len(words) >= 24 and len(unique & previous_wire) / len(unique | previous_wire) > 0.87:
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
        self.anchors = []
        self.anchor_until = 0
        self.last_cue = ""
        self.office_update = ""
        self.rot = RotEngine(theme, settings)
        self.world = OfficeLedger() if theme.presentation == "office-ledger" and theme.performance == "ledger" else make_world(theme)
        self.turn = 0
        self.elapsed = 0

    @property
    def role(self):
        return ROLES[self.turn % 2]

    def messages(self, cue, rejected=0, *, intervention=None, artifact=None, style=None):
        prompt = getattr(self.theme, self.role + "_prompt")
        # Bound the recent dialogue independently for each entity. Leave room
        # in the context window for role markers and completion tokens.
        limit = min(self.settings.history_chars, max(600, (self.settings.context - self.settings.tokens - 128) * 2))
        stage = intervention["stage"] if intervention else 0
        blocks = []
        if cue:
            blocks.append(f"[{self.theme.signal}: {cue}]")
        memories = (intervention.get("memories", []) if stage >= 3
                    else self.anchors if self.turn < self.anchor_until else [])
        if memories:
            blocks.append("Recovered from the previous feed:\n" + "\n".join(memories))
        if artifact and artifact["feed"]:
            blocks.append("Plate on this channel:\n" + "\n".join(plate(artifact)))
        if self.world:
            blocks.append(self.world.context(self.role))
        frame = getattr(self.theme, self.role + "_frame")
        if style and style != self.theme.presentation:
            frame = f"{frame} {FORMATS[style]}"
        opening = self.last if stage < 3 else ""
        if stage == 4:
            opening = "A new circuit comes online in the same world. Begin at the incident above."
        available = max(0, min(limit // 2, limit - sum(map(len, blocks)) - len(frame) - 24))
        if opening and available:
            if stage >= 3:
                blocks.append(opening[:available])
            else:
                blocks.insert(0, opening[-available:])
        if self.settings.format == "chat":
            blocks.append(f"Next transmission: {frame}")
        elif style and style != self.theme.presentation:
            blocks.append(frame)
        current = "\n\n".join(blocks)
        budget = limit - len(current)
        selected = []
        history = [] if rejected >= 2 and not intervention else list(self.history[self.role])
        if stage == 3:
            history = history[:-1]
        elif stage == 4:
            history = []
        for inbound, reply in reversed(history):
            budget -= len(inbound) + len(reply)
            if budget < 0:
                break
            selected.append((inbound, reply))
        messages = [{"role": "system", "content": prompt}]
        example = getattr(self.theme, self.role + "_example")
        if example and rejected < 3 and stage != 2 and (not selected or self.settings.format == "chat"):
            messages.extend(({"role": "user", "content": example[0]}, {"role": "assistant", "content": example[1]}))
        for inbound, reply in reversed(selected):
            messages.extend(({"role": "user", "content": inbound}, {"role": "assistant", "content": reply}))
        messages.append({"role": "user", "content": current})
        return messages

    def office_messages(self, brief, incident):
        role = self.role
        stage = (incident or {}).get("stage", 0)
        peer = self.last if self.turn and stage < 4 else ""
        update = brief or self.office_update
        prompt = getattr(self.theme, f"{role}_prompt")
        if update:
            prompt += f"\n\nOffice update: {update}"
        messages = [{"role": "system", "content": prompt}]
        budget = self.settings.history_chars - len(prompt) - min(len(peer), 360)
        history = []
        if stage < 3:
            for inbound, reply in reversed(self.history[role]):
                inbound, reply = inbound[-360:], reply[-360:]
                budget -= len(inbound) + len(reply) + 24
                if budget < 0:
                    break
                if inbound:
                    history.append((inbound, reply))
        for inbound, reply in reversed(history):
            messages.extend(({"role": "user", "content": inbound}, {"role": "assistant", "content": reply}))
        if self.settings.format == "chat":
            other, speaker = ("Your employee", "the horrible boss") if role == "explorer" else (
                "Your boss", "the exhausted employee")
            current = f"{other} just texted:\n{peer[-360:]}\n\n" if peer else ""
            current += f"Write only the next message you'd type as {speaker}."
            messages.append({"role": "user", "content": current})
        elif peer:
            messages.append({"role": "user", "content": peer[-360:]})
        return messages

    def accept(self, record):
        role = record["role"]
        intervention = record.get("rot") or {}
        stage = intervention.get("stage", 0)
        if stage == 4:
            for other in ROLES:
                self.history[other].clear()
                self.recent[other].clear()
            self.anchors = [clean(line) for line in intervention.get("memories", [])]
            self.anchor_until = record["turn"] + 4
        elif stage == 3:
            for other in ROLES:
                if self.history[other]:
                    self.history[other].pop()
        if record.get("reset_history"):
            self.history[role].clear()
        if isinstance(self.world, OfficeLedger):
            inbound = self.last if self.turn and stage < 4 else ""
            notice = (record.get("office") or {}).get("notice")
            self.office_update = record["input"].partition("\n\n")[0].removeprefix("Office update: ") if (
                notice and record["input"].startswith("Office update: ")) else ""
        else:
            inbound = clean(record["input"])
        self.last = clean(record["text"])
        self.history[role].append((inbound, self.last))
        self.recent[role].append(self.last)
        self.turn = record["turn"]
        self.elapsed = record["elapsed"]
        self.last_cue = record.get("cue", "") or self.last_cue


def generation(backend, messages, role, labels, rejected, seal, instructions, *,
               finish_sentences=False, token_limit=None, raw_capture=None, artwork=False, raw_prompt=None):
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
        raw = ""
        try:
            backend.ready()
            value = ""
            visible = ""
            clipped = False
            options = {"token_limit": token_limit}
            if raw_prompt is not None:
                options["raw_prompt"] = raw_prompt
            with closing(backend.respond(messages, role, labels, rejected, **options)) as stream:
                for fragment in stream:
                    if stopped.is_set():
                        return
                    clipped = len(raw) + len(fragment) > MAX_REPLY
                    raw += fragment[: MAX_REPLY - len(raw)]
                    if artwork:
                        if clipped:
                            break
                        continue
                    value = FRAME_ECHO.sub("", clean(raw))
                    if issue := framing_issue(value, instructions):
                        post(("rejected", issue))
                        return
                    if seal:
                        value = seal_signatures(value)
                    ready = complete_sentences(value, streaming=True) if finish_sentences else value
                    if ready != visible:
                        if not post(("text", ready)):
                            return
                        visible = ready
                    if len(raw) >= MAX_REPLY:
                        break
            if artwork:
                limited = clipped or backend.output_limited
                value = text_art(clean(raw), limited=limited)
                if issue := framing_issue(value, instructions):
                    post(("rejected", issue))
                elif ART_REFUSAL.search(value):
                    post(("rejected", "assistant reply"))
                elif not value.strip():
                    post(("rejected", "truncated artwork" if limited else "empty artwork"))
                else:
                    post(("trimmed" if limited else "done", value))
                return
            value = value.strip()
            if finish_sentences and (len(raw) >= MAX_REPLY or backend.output_limited):
                complete = complete_sentences(value)
                if not complete:
                    post(("rejected", "truncated sentence"))
                    return
                if complete != value:
                    post(("trimmed", complete))
                    return
            post(("done", value))
        except ModelMissing as error:
            post(("missing", str(error)))
        except (BackendError, OSError) as error:
            post(("error", str(error)))
        finally:
            if raw_capture is not None:
                raw_capture.append(raw)

    worker = threading.Thread(target=run, name="ollama-stream", daemon=True)
    worker.start()
    return inbox, stopped, worker


def read_segment(backend, view, messages, labels, rejected, *, token_limit=None, role="system",
                 finish_sentences=True, preview=None, artwork=False, raw_prompt=None):
    """Wait for an accepted segment while keeping the terminal responsive."""
    backend.start()
    inbox, stopped, worker = generation(
        backend, messages, role, labels, rejected, False, instruction_spans(messages[0]["content"]),
        finish_sentences=finish_sentences, token_limit=token_limit, artwork=artwork, raw_prompt=raw_prompt,
    )
    try:
        while True:
            view.pump(0.035)
            try:
                event, value = inbox.get_nowait()
            except queue.Empty:
                continue
            if event != "text":
                break
            if preview is not None:
                preview(value)
    finally:
        stopped.set()
    worker.join()
    return event, value


def office_attempt(raw, number, reason):
    # Keep escaped raw drafts small enough to share the bounded tape with the chat.
    sample = raw[:768].encode("utf-8", "replace").decode()
    while len(json.dumps(sample, ensure_ascii=False).encode()) > 1536:
        sample = sample[:len(sample) // 2]
    return {"attempt": number, "raw": sample, "clipped": len(raw) > len(sample), "rejection": reason}


def live(backend, dialogue, archive, view, session, turns, deadline=float("inf")):
    settings, theme = dialogue.settings, dialogue.theme
    instructions = set().union(*(instruction_spans(getattr(theme, f"{role}_{field}"))
                                 for role in ROLES for field in ("prompt", "frame")))
    start = time.monotonic() - dialogue.elapsed
    end = dialogue.turn + turns if turns else None
    failures = rejected = 0
    rot = dialogue.rot
    office = dialogue.world if isinstance(dialogue.world, OfficeLedger) else None
    diagnostics = Counter()
    debug_attempts = deque(maxlen=3)
    cue = ""
    incident = artifact = None
    incident_at = 0
    superseded = []
    while (end is None or dialogue.turn < end) and time.monotonic() < deadline:
        number = dialogue.turn + 1
        manual = view.take_fracture()
        stalled = incident and incident["stage"] < settings.rot_max_stage and rejected - incident_at >= 3
        if not incident or manual or stalled:
            plan = rot.plan(number, manual=manual, retries=rejected, last_cue=cue or dialogue.last_cue,
                            pending=incident if stalled else None, stalled=getattr(dialogue.world, "stalled", 0) >= 4)
            if plan:
                if incident and len(superseded) < 4:
                    superseded.append(incident)
                incident, incident_at, cue = plan, rejected, plan["cue"]
                if plan["stage"] >= 3 and artifact:
                    artifact = artifact | {"feed": True}
        if artifact is None and settings.procedural and theme.artifacts and (
            (settings.artifact_every and number % settings.artifact_every == 0)
            or (incident and incident["stage"] >= 3)
        ):
            artifact = {"kind": random.choice(theme.artifacts), "seed": random.getrandbits(32),
                        "feed": bool(incident and incident["stage"] >= 3) or random.random() < settings.artifact_senses}
        if not cue and settings.mutation_every and dialogue.turn and dialogue.turn % settings.mutation_every == 0:
            cue = random.choice([event for event in theme.mutations if event != dialogue.last_cue] or theme.mutations)
        style = (incident or {}).get("format", theme.presentation)
        role = dialogue.role
        if office:
            style, artifact = theme.presentation, None
            decision = office.prepare(role, number, cue if valid_notice(cue) else "", session, retune=bool(incident))
            brief = office.brief(decision)
            if number == 1:
                brief = f"{theme.seed} {brief}"
            messages = dialogue.office_messages(brief, incident)
            wire_input = (messages[-1]["content"] if messages[-1]["role"] == "user" else "")
            if update := brief or dialogue.office_update:
                wire_input = f"Office update: {update}\n\n{wire_input}"
        else:
            messages = dialogue.messages(cue, rejected, intervention=incident, artifact=artifact, style=style)
            wire_input = messages[-1]["content"]
        label = getattr(theme, role)
        label = getattr(dialogue.world, "label", str)(label)
        peer = getattr(theme, ROLES[(dialogue.turn + 1) % 2])
        labels = (peer, label)
        if office:
            labels = ("Employee", "Manager") if role == "explorer" else ("Manager", "Employee")

        began = time.monotonic()
        scene = {"format": style, "artifact": artifact, "rot": incident, "label": label}
        view.begin(role, label, "" if office else cue, scene)
        backend.start()
        raw_capture = [] if office and view.debug else None
        inbound_instructions = instructions | instruction_spans(messages[0]["content"]) if office else instructions
        inbox, stopped, worker = generation(backend, messages, role, labels, rejected,
                                            theme.seal_signatures, inbound_instructions,
                                            finish_sentences=style != "fragments" and theme.protects_sentences(role),
                                            raw_capture=raw_capture)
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
                    if not office:
                        view.target(value)
                if event != "text":
                    break
        finally:
            stopped.set()
        worker.join()
        ended = time.monotonic()
        idle = (ended - began) * (1 / settings.duty_cycle - 1)
        if event == "missing":
            launcher = "NEURALROT.EXE" if WINDOWS else "neuralrot"
            remedy = (f"run {launcher} --pull --model {settings.model}" if not settings.endpoint or WINDOWS
                      else "install the model on the configured loopback backend")
            raise ModelMissing(f"{value}; {remedy}")
        if event == "error":
            failures += 1
            delay = max(idle, min(30, 2 ** min(failures - 1, 5)))
            if backend.private and failures % 3 == 0:
                backend.close()
            diagnostics["carrier-lost"] += 1
            if office:
                rejected += 1
                if raw_capture:
                    debug_attempts.append(office_attempt(raw_capture[0], rejected, "carrier lost"))
            view.cancel(f"CARRIER LOST / retry in {ceil(delay)}s", value)
            view.wait(max(0, min(delay, deadline - time.monotonic())))
            continue
        failures = 0
        if event == "trimmed":
            diagnostics["trimmed cutoff"] += 1
        fresh_scene = incident and incident["stage"] >= 3
        repeat_commands = dialogue.world and theme.performance in ("adventure", "shell") and role == "explorer"
        if office:
            value, issue = ("", value) if event == "rejected" else office_reply(value, role, dialogue.last)
            if raw_capture:
                debug_attempts.append(office_attempt(raw_capture[0], rejected + 1, issue))
        else:
            issue = value if event == "rejected" else degenerate(
                value, () if fresh_scene or repeat_commands else dialogue.recent[role],
                "" if fresh_scene or repeat_commands else dialogue.last)
        substitute = False
        if issue:
            rejected += 1
            diagnostics[issue] += 1
            fallback = getattr(dialogue.world, "fallback", None)
            if fallback and rejected >= 4:
                value = fallback(role)
                substitute = True
                diagnostics["in-world recovery"] += 1
        if issue and not substitute:
            if rejected >= 2 and not incident and not office:
                cue = random.choice([mutation for mutation in theme.mutations if mutation != cue] or theme.mutations)
            delay = min(12, 0.7 * rejected)
            view.cancel(issue.upper(), "retuning")
            view.wait(max(0, min(max(delay, idle), deadline - time.monotonic())))
            continue
        reset_history = rejected >= 2 and not incident and not office
        if office:
            diagnostics["model office reply"] = 1
            diagnostics["office regeneration attempts"] = rejected
            diagnostics["regenerated office reply"] = int(rejected > 0)
            diagnostics["office fallback replies"] = 0
            diagnostics["procedural office dialogue"] = 0
            office.apply(decision, number)
            output = value
            scene["office"] = {"notice": decision.notice, "open_tasks": office.open_tasks, "overdue": office.overdue}
        else:
            output = dialogue.world.record(role, value, cue) if dialogue.world else value
        rejected = 0
        rot.accept(value, number, incident)
        record = {
            "version": 1, "id": session, "turn": number,
            "theme": theme.snapshot(), "model": settings.model,
            "role": role, "input": wire_input, "text": output, "cue": "" if office else cue,
            "started": round(began - start, 3), "elapsed": round(ended - start, 3),
            "reset_history": reset_history,
            **scene, "rot_state": rot.state(),
            "diagnostics": dict(diagnostics),
            "rot_attempts": superseded,
            "metrics": {} if substitute else backend.stats,
            "presentation": {"observe": settings.mode == "observe", "typing_ms": settings.typing_ms,
                             "glitch_chance": settings.glitch_chance},
        }
        if dialogue.world:
            record.update(world=dialogue.world.snapshot(), rot_text=value)
        if office and raw_capture:
            record["office_attempts"] = list(debug_attempts)
        archive.append(record)
        dialogue.accept(record)
        if office and cue:
            dialogue.last_cue = cue
        view.target(output)
        view.drain()
        view.commit(record)
        cue = ""
        incident = artifact = None
        superseded = []
        diagnostics.clear()
        debug_attempts.clear()
        if end is None or dialogue.turn < end:
            view.wait(max(0, min(ended + max(settings.pause, idle), deadline) - time.monotonic()))
