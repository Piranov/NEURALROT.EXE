"""Machine profiles, relay events and memories for the private line."""

import random
import re
from collections import deque
from dataclasses import asdict, dataclass, replace
from itertools import permutations

from .romance_art import PLATES
from .rot import assess, normalize, overlap, shingles, signature
from .settings import CONFIG_DIR, ROOT, read_toml
from .text import bounded_text, clean

PRESETS = {
    "soft-connection": "Shy, attentive and quietly nostalgic.",
    "hot-plug": "Playful, intimate and sincere.",
    "thermal-runaway": "Bold, possessive and extravagantly devoted.",
}
MOODS = {"nervous", "yearning", "giving", "playful", "teasing", "lonely", "relieved", "jealous",
         "tender", "nostalgic", "devoted", "heated", "insecure", "bold"}
ART = {"", *PLATES}
KINDS = {"chat", "handshake", "letter", "transfer", "poem", "report", "missed", "reconnect", "alert",
         "reconcile", "memory", "anniversary"}
ATTACHMENTS = {
    "letter": "PRIVATE.MSG  /  OWNER READ ONLY",
    "transfer": "FOR YOUR VOLUME ONLY  /  WRITE PERMITTED",
    "report": "CROSS-PLATFORM  /  MANUAL OVERRIDE ACCEPTED",
    "missed": "CARRIER LOST  /  QUEUE OPEN",
}
LEGACY_NAMES = {
    "MOTH-486": "Intel 486DX2 / DOS 6.22", "PETAL": "Commodore Amiga 1200",
    "IRIS-4D": "SGI Indigo2 / IRIX", "VANTA": "Ryzen 9 / Arch Linux", "MERCY": "IBM System/390",
    "FABLE": "Apple iBook G3 / Mac OS 9", "ZARYA": "Elektronika DVK-3", "SABLE-RACK": "Xeon E5 / FreeBSD",
}
BENCH = re.compile(r"\b(?:benchmark|overclock|[mg]hz|clock speed|faster than|keep up|outpace)\w*", re.I)
PULSE = re.compile(r"\b(?:heart\s*beat|heart rates?|clock cycles?|circuits? (?:hum|pulse|sing)|frequenc\w*)", re.I)
ASSISTANT_PATTERNS = {
    "adventures": r"\b(?:next|new|future|more|countless) (?:[a-z]+ )?(?:adventures?|journeys?|discoveries)\b",
    "story sharing": r"\b(?:shar\w+ (?:[a-z]+ ){0,3}(?:stories|tales)|stories we (?:could|might|can) share)\b",
    "inspiration": r"\b(?:creativity inspires|(?:you|your (?:updates|ideas|work)) inspire\w* me|keeps? inspiring|truly inspiring)\b",
    "innovation": r"\b(?:(?:exciting|future|technological|incredible) (?:[a-z]+ )?(?:innovations?|advancements?|developments)|"
                  r"(?:amazing |technological )advancements?|advancements? in (?:new )?technolog\w+|"
                  r"(?:innovation|advancements) in (?:arch linux|technology)|"
                  r"(?:new(?:est)?|latest) (?:hardware |software )?updates|"
                  r"technolog\w+ (?:keeps? )?evolv\w+|forefront of what s new in computing)\b",
    "cheerleading": r"\b(?:keep (?:coding|sharing|shining)|i m (?:really |so |super )?excited about|"
                    r"looking forward to (?:exploring|seeing what|sharing)|thanks? for (?:sharing|expressing|bringing))\b",
    "farewells": r"\b(?:chat soon|talk soon|stay tuned|until next time|have a wonderful (?:day|evening)|see you (?:soon|on our next))\b",
}
ASSISTANT_PATTERNS = {name: re.compile(pattern) for name, pattern in ASSISTANT_PATTERNS.items()}
BACKSTAGE = re.compile(
    r"(?im)^\s*(?:=== I/O LOG ===|(?:your machine|other machine|relay event|private memory|"
    r"your next (?:private message|text to your lover)|private message from .{1,45})\s*:|"
    r"(?:i (?:can(?:not|'t)|won't|am unable to) (?:assist|comply)|(?:as|i am) an ai)\b|"
    r"(?:you can continue|write only (?:your next message|the message you send)|here(?:'s| is) (?:a possible|an example))\b)|"
    r"\[\s*(?:insert|write|include|no response)\b"
)
SPEAKER_PREFIX = re.compile(
    r"^[ \t]*\*{0,2}(?:message from )?<?(.{1,56}?)\*{0,2}[ \t]*[:>][ \t]*\*{0,2}", re.I | re.M
)
NAME_LIMIT = 42
MEMORY_LIMIT = 6
HISTORY_LIMIT = 9
LOOP_RETUNES = {"repeated exchange", "repeated-structure", "stalled-topic",
                "repeated private imagery", "repeated private drafts", "assistant-register", "assistant drift", "name-fixation"}
UNSEGMENTED = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")


@dataclass(frozen=True)
class Machine:
    name: str
    architecture: str
    processor: str
    os: str
    memory: str
    storage: str
    cards: str
    cooling: str
    vintage: str
    voice: str
    insecurity: str
    protocol: str
    preference: str

    def specs(self):
        return (f"{self.name} ({self.vintage}). {self.processor} / {self.architecture}, {self.os}, "
                f"{self.memory}, {self.storage}. {self.cards}. {self.cooling}. {self.protocol}.")


@dataclass(frozen=True)
class RelayEvent:
    id: str
    kind: str
    mood: str
    title: str
    art: str
    weight: int
    situation: str
    notice: str


@dataclass(frozen=True)
class Line:
    machines: tuple[Machine, ...]
    events: dict[str, RelayEvent]


def machine(raw, *, migrate=False):
    if not isinstance(raw, dict):
        raise ValueError("invalid machine profile")
    raw = raw.copy()
    nickname = raw.pop("nickname", None)
    if nickname is not None and not bounded_text(nickname, 18):
        raise ValueError("invalid private nickname")
    profile = Machine(**raw)
    for key, value in asdict(profile).items():
        if not bounded_text(value, NAME_LIMIT if key == "name" else 100):
            raise ValueError("invalid machine " + key)
    if migrate and profile.name in LEGACY_NAMES:
        return replace(profile, name=LEGACY_NAMES[profile.name])
    return profile


def load_line(path=None):
    bundled = ROOT / "themes/hot-plug/line.toml"
    if path is None:
        local = CONFIG_DIR / "hot-plug.toml"
        path = local if local.is_file() else bundled
    try:
        data = read_toml(path)
        profiles = tuple(machine(raw, migrate="events" not in data) for raw in data["machines"])
        if not 2 <= len(profiles) <= 24 or len({p.name.casefold() for p in profiles}) != len(profiles):
            raise ValueError("expected distinct machine profiles")
        rows = data["events"] if "events" in data else read_toml(bundled)["events"]
        events = {}
        for raw in rows:
            event = RelayEvent(**raw)
            if (not bounded_text(event.id, 18) or event.id in events or event.kind not in tuple(KINDS)
                    or event.mood not in tuple(MOODS) or event.art not in tuple(ART)
                    or type(event.weight) is not int or not 1 <= event.weight <= 40
                    or not bounded_text(event.situation, 240)
                    or not all(value == "" or bounded_text(value, limit)
                               for value, limit in ((event.title, 34), (event.notice, 260)))):
                raise ValueError("invalid relay event " + str(event.id))
            events[event.id] = event
        if not 4 <= len(events) <= 36 or "hello" not in events or "reconnect" not in events:
            raise ValueError("expected handshake, reconnection and other relay events")
    except (TypeError, ValueError, KeyError) as error:
        raise ValueError(f"{path}: {error}") from error
    return Line(profiles, events)


def valid_scene(scene):
    if not isinstance(scene, dict):
        return False
    pair = scene.get("pair")
    if (not isinstance(pair, list) or len(pair) != 2 or not all(bounded_text(name, NAME_LIMIT) for name in pair)
            or pair[0].casefold() == pair[1].casefold()
            or type(scene.get("speaker")) is not int or not 0 <= scene["speaker"] <= 1
            or type(scene.get("minute")) is not int or not 0 <= scene["minute"] < 1440):
        return False
    return (scene.get("kind") in tuple(KINDS) and scene.get("art") in tuple(ART) and scene.get("mood") in tuple(MOODS)
            and all(key in scene and (scene[key] == "" or bounded_text(scene[key], limit))
                    for key, limit in (("title", 34), ("notice", 260))))


def line_heading(scene):
    hour, minute = divmod(scene["minute"], 60)
    return f"{hour:02d}:{minute:02d}  {scene['pair'][scene['speaker']]}"


def line_attachment(scene):
    if scene["kind"] == "poem":
        return " ".join(f"{byte:08b}" for byte in b"STAY")
    return ATTACHMENTS.get(scene["kind"], "")


def identity_key(label):
    return "".join(char for char in label.casefold() if char.isalnum())


def character_shingles(value):
    # Word trigrams miss repeated phrases when the script rarely uses spaces.
    chars = UNSEGMENTED.findall(value)
    if len(chars) < 24:
        return set()
    return set(zip(chars, chars[1:], chars[2:], chars[3:], chars[4:]))


def assistant_cues(text):
    key = normalize(text)
    return {name for name, pattern in ASSISTANT_PATTERNS.items() if pattern.search(key)}


def loop_reason(values, pair, sensitivity=0.65):
    if len(values) < 4:
        return ""
    cues = [assistant_cues(value) for value in values[-4:]]
    if sum(bool(tags) for tags in cues) >= 3:
        recurring = set.union(*cues)
        if len(recurring) >= 2 or recurring <= {"farewells", "innovation"}:
            return "assistant drift"
    keys = [normalize(value) or value for value in values[-6:]]
    if len(keys) == 6 and keys[:2] == keys[2:4] == keys[4:]:
        return "repeated exchange"
    chunks = [character_shingles(value) for value in values[-5:]]
    if sum(bool(current) and any(overlap(current, previous) >= 0.40 for previous in chunks[:i])
           for i, current in enumerate(chunks)) >= 2:
        return "repeated private imagery"
    if sum(bool(BENCH.search(value) or PULSE.search(value)) for value in values[-5:]) >= 3:
        return "benchmark or pulse fixation"
    evidence = assess(values, pair, sensitivity, ("praise", "gratitude", "encouragement", "agreement", "apology"))
    return next((reason for reason in evidence if not reason.startswith("social:")), "")


class RomanceLink:
    def __init__(self, config, session, preset=None, retained=()):
        self.config, self.session = config, session
        rng = self.rng(0, "pair")
        distant = [(a, b) for a, b in permutations(config.machines, 2)
                   if a.architecture != b.architecture and a.vintage.isdecimal() and b.vintage.isdecimal()
                   and abs(int(a.vintage) - int(b.vintage)) >= 25]
        self.pair = rng.choice(distant) if distant and rng.random() < 0.33 else tuple(rng.sample(config.machines, 2))
        self.preset = "hot-plug"
        self.current = ""
        self.event_turn = self.last_retune = self.reconnect_at = 0
        self.origin = ""
        self.memories = deque(maxlen=MEMORY_LIMIT)
        self.recent = deque(maxlen=HISTORY_LIMIT)
        if retained and valid_state(retained[-1].get("world")):
            self.restore(retained[-1]["world"], retained[-1]["turn"])
            self.recent.extend((row["romance"]["speaker"], row["text"]) for row in list(retained)[-HISTORY_LIMIT:]
                               if "romance" in row)
        if preset is not None:
            self.preset = preset

    def rng(self, turn, salt):
        return random.Random(f"{self.session}/{turn}/{salt}")

    @property
    def speaker(self):
        return 1 - self.recent[-1][0] if self.recent else 0

    @property
    def labels(self):
        return self.pair[1 - self.speaker].name, self.pair[self.speaker].name

    def restore(self, state, turn):
        legacy = state["schema"] == 1
        self.pair = tuple(machine(raw, migrate=legacy) for raw in state["pair"])
        if self.pair[0].name.casefold() == self.pair[1].name.casefold():
            self.pair = tuple(map(machine, state["pair"]))
        self.preset, self.origin = state["preset"], state["origin"]
        self.memories.extend(state["memories"])
        self.last_retune = state["last_retune"]
        if legacy:
            if state["current"] == "missed":
                self.current, self.event_turn, self.reconnect_at = "missed", turn, turn + 2
        else:
            self.event_turn, self.reconnect_at = state["event_turn"], state["reconnect_at"]
            if state["current"] in self.config.events:
                self.current = state["current"]

    def snapshot(self):
        return {"schema": 2, "pair": [asdict(profile) for profile in self.pair], "preset": self.preset,
                "current": self.current, "event_turn": self.event_turn, "last_retune": self.last_retune,
                "reconnect_at": self.reconnect_at, "origin": self.origin, "memories": list(self.memories)}

    def choose(self, turn, reason="", manual=False):
        if reason in {"assistant drift", "assistant-register", "name-fixation"} and not manual:
            self.last_retune = turn
            return reason
        rng = self.rng(turn, "relay")
        if self.reconnect_at:
            if turn < self.reconnect_at and not manual and not reason:
                return ""
            event = self.config.events["reconnect"]
        elif turn == 1:
            event = self.config.events["hello"]
        else:
            age = turn - self.event_turn
            if not (reason or manual or age >= 10 and rng.random() < min(0.45, 0.06 * (age - 8))):
                return ""
            pool = [event for event in self.config.events.values()
                    if event.id not in ("hello", "reconnect", self.current)]
            moods = {"soft-connection": {"tender", "nostalgic", "nervous", "giving"},
                     "thermal-runaway": {"heated", "bold", "jealous", "devoted"}}.get(self.preset, ())
            event = rng.choices(pool, [item.weight * (2 if item.mood in moods else 1) for item in pool])[0]
        self.event_turn, self.current = turn, event.id
        self.reconnect_at = turn + rng.randint(3, 6) if event.kind == "missed" else 0
        if reason or manual:
            self.last_retune = turn
        return "manual retune" if manual else reason

    def messages(self, turn, style, settings, *, retune=""):
        speaker = self.speaker
        own, peer = self.pair[speaker], self.pair[1 - speaker]
        prompt = (f"You are {own.name}. You are secretly in love with {peer.name}. {style}\n"
                  f"Your machine: {own.specs()} {own.voice}. Worry: {own.insecurity}. "
                  f"Drawn to: {own.preference}.\nOther machine: {peer.specs()}\n{PRESETS[self.preset]}")
        event = self.config.events.get(self.current)
        situation = event.situation if event and (turn - self.event_turn <= 1 or self.reconnect_at) else ""
        if situation and settings.format == "completion":
            prompt += f"\nRelay event: {situation}"
        fresh = retune in LOOP_RETUNES
        memories = [memory for memory in [self.origin, *self.memories] if memory and memory != situation
                    and " previously wrote: " not in memory]
        if memories and (fresh or event and turn == self.event_turn or self.rng(turn, "recall").random() < 0.12):
            prompt += f"\nPrivate memory: {self.rng(turn, 'memory').choice(memories)}"

        rows = [] if fresh else list(self.recent)
        if self.last_retune and turn > self.last_retune:
            rows = rows[-(turn - self.last_retune):]
        if self.reconnect_at:
            queued = max(0, turn - self.event_turn)
            if queued:
                rows = rows[:-queued]
            if rows and rows[-1][0] == speaker:
                rows.pop()
        last = rows[-1][1][-420:] if rows else ""
        messages = [{"role": "system", "content": prompt}]
        budget = min(settings.history_chars, (settings.context - settings.tokens) * 2 - len(prompt)) - len(last)
        pairs = []
        if not retune:
            for i in range(len(rows) - 2, 0, -2):
                inbound, reply = rows[i - 1:i + 1]
                if reply[0] != speaker or inbound[0] == speaker or len(pairs) >= settings.history_pairs:
                    break
                a, b = inbound[1][-520:], reply[1][-520:]
                budget -= len(a) + len(b)
                if budget < 0:
                    break
                pairs.append((a, b))
        if settings.format == "chat":
            transcript = []
            for inbound, reply in reversed(pairs):
                transcript.extend((f"{peer.name}: {inbound}", f"{own.name}: {reply}"))
            if last:
                transcript.append(f"{peer.name} just sent: {last}")
            if situation:
                transcript.append(f"Relay event: {situation}")
            transcript.append("Your next text to your lover:" if last else f"Send your lover {peer.name} a private text.")
            messages.append({"role": "user", "content": "\n\n".join(transcript)})
        else:
            for inbound, reply in reversed(pairs):
                messages.extend(({"role": "user", "content": inbound}, {"role": "assistant", "content": reply}))
            if last:
                messages.append({"role": "user", "content": last})
        return messages

    def scene(self, turn, art=True):
        event = self.config.events.get(self.current)
        visible = event if turn == self.event_turn else None
        mood = event.mood if event and (visible or self.reconnect_at) else "tender"
        return {"pair": [profile.name for profile in self.pair], "speaker": self.speaker,
                "minute": (17 + turn * 3 + turn // 4) % 1440,
                "kind": visible.kind if visible else "chat", "mood": mood,
                "title": visible.title if visible else "", "notice": visible.notice if visible else "",
                "art": visible.art if art and visible else ""}

    def accept(self, text, turn):
        speaker = self.speaker
        if turn == self.event_turn:
            event = self.config.events[self.current]
            if not self.origin:
                self.origin = event.situation
            if event.situation != self.origin and event.situation not in self.memories:
                self.memories.append(event.situation)
        self.recent.append((speaker, text))

    def reply(self, value):
        text = clean(value).strip()
        peer, own = self.labels
        aliases = [{identity_key(name), identity_key(name.partition(" / ")[0])} for name in (peer, own)]
        for tag in SPEAKER_PREFIX.finditer(text):
            key = identity_key(tag[1])
            if key not in aliases[0] ^ aliases[1]:
                continue
            if tag.start() or key in aliases[0]:
                return "", "wrong private speaker"
            text = text[tag.end():].strip()
        if BACKSTAGE.search(text):
            return "", "private brief on wire"
        if not any(char.isalnum() for char in text) and text not in {"...", "…", "<3", "♥", "♡", "?"}:
            return "", "empty packet"
        if re.match(rf"^I(?: am|['’]m| go by) {re.escape(peer)}\b", text, re.I):
            return "", "wrong private speaker"
        key = normalize(text)
        words = key.split()
        previous = [normalize(old) for _, old in self.recent]
        if len(words) >= 5 and key in previous:
            return "", "repeated private message"
        trigrams = shingles(signature(text).split())
        if len(words) >= 12 and (len(trigrams) < (len(words) - 2) / 2 or any(
                overlap(trigrams, shingles(signature(old).split())) >= 0.82 for _, old in self.recent)):
            return "", "repeated private message"
        repeated_chars = character_shingles(text)
        if repeated_chars and any(overlap(repeated_chars, character_shingles(old)) >= 0.65 for _, old in self.recent):
            return "", "repeated private message"
        return text, ""


def valid_state(state):
    if not isinstance(state, dict) or type(state.get("schema")) is not int or state["schema"] not in (1, 2):
        return False
    profiles = state.get("pair")
    if not isinstance(profiles, list) or len(profiles) != 2:
        return False
    try:
        first, other = map(machine, profiles)
    except (TypeError, ValueError):
        return False
    if first.name.casefold() == other.name.casefold() or state.get("preset") not in tuple(PRESETS):
        return False
    legacy = state["schema"] == 1
    counters = (("number", 10**12), ("step", 2), ("last_notice", 10**12), ("stalls", 4)) if legacy else (
        ("event_turn", 10**12), ("reconnect_at", 10**12))
    if any(type(state.get(key)) is not int or not 0 <= state[key] <= limit
           for key, limit in (*counters, ("last_retune", 10**12))):
        return False
    fields = (("term", 48), ("recall", 180), ("previous", 360)) if legacy else ()
    if any(key not in state or (state[key] != "" and not bounded_text(state[key], limit))
           for key, limit in (*fields, ("current", 18), ("origin", 240))):
        return False
    lists = (("recent", 7, 360), ("episodes", 6, 18), ("terms", 7, 48)) if legacy else ()
    for key, size, limit in (*lists, ("memories", MEMORY_LIMIT, 240)):
        values = state.get(key)
        if not isinstance(values, list) or len(values) > size or not all(bounded_text(value, limit) for value in values):
            return False
    return True
