"""The private line's authorable cast, episodes and compact relationship memory."""

import random
import re
from collections import deque
from dataclasses import asdict, dataclass
from string import Formatter

from .romance_art import PLATES
from .rot import assess, normalize, overlap, shingles, signature
from .settings import CONFIG_DIR, ROOT, read_toml
from .text import bounded_text, clean, complete_sentences

PRESETS = {
    "soft-connection": "Shy, attentive and quietly nostalgic. Make a small admission.",
    "hot-plug": "Playfully suggestive and sincere. Make the machine detail feel intimate.",
    "thermal-runaway": "Bold, possessive and extravagantly devoted. Make a specific declaration.",
}
MOODS = {"nervous", "yearning", "giving", "playful", "teasing", "lonely", "relieved", "jealous",
         "tender", "nostalgic", "devoted", "heated", "insecure", "bold"}
ART = {"", *PLATES}
KINDS = {"chat", "handshake", "letter", "transfer", "poem", "report", "missed", "reconnect", "alert",
         "reconcile", "memory", "anniversary"}
FOLLOW = {"missed": "reconnect", "jealous": "reconcile"}
RESERVED = {"hello", *FOLLOW.values()}
PREFIX = re.compile(r"^\s*(?:[^\n]{1,30}:|\[|[-#*]{1,3} )")
BENCH = re.compile(r"\b(?:benchmark|overclock|[mg]hz|clock speed|faster than|keep up|outpace)\w*", re.I)
PULSE = re.compile(r"\b(?:heart\s*beat|heart rates?|clock cycles?|circuits? (?:hum|pulse|sing)|frequenc\w*)", re.I)
VAGUE = re.compile(r"\b(?:amazing|wonderful|incredible|perfect|my love|love you|beautiful)\b", re.I)
HOUSEKEEPING = re.compile(
    r"\b(?:as an ai|both machines|in this scene|the scene|here(?:'s| is) (?:a|my)|in your own voice|"
    r"(?:my|your) profile|the reader|the characters|first person|my partner's|your favorite protocol|"
    r"i (?:can(?:not|'t)|won't|don't feel comfortable) (?:assist|discuss|initiat|creat|engag)|"
    r"more meaningful exchange|sharing ideas|resonates deeply|relationship framework|i understand your concern|"
    r"a testament to (?:our|the)|in a way that transcends|the essence of communication|seamlessly)\b", re.I
)
TECHNICAL = re.compile(r"\b(?:[a-z0-9_-]+\.(?:txt|zip|bin|rom|sys|img|log)|0x[\da-f]+|"
                       r"flopp(?:y|ies)|firmware|capacitor|transistor|backplane|xmodem|zmodem|"
                       r"[a-z]+(?:socket|port)|scsi|nvme|ide|sata|genlock|power supply|eeprom|"
                       r"kernel|interrupt|mount point|sectors?|platters?|parity|registers?|heat ?sink|"
                       r"fan bearings?|cache lines?|boot (?:sector|disk)|disk drives?|carrier detect)\b", re.I)
DIRECT = re.compile(r"\b(?:you|your|yours|we|our|us)\b", re.I)
SELF_AS_OBJECT = re.compile(r"\bi(?:'m| am) (?:just )?(?:an? )(?:\w+ ){0,2}(?:floppy|diskette|memory chip)\b", re.I)
PREFERRED_PROTOCOL = re.compile(r"\bmy favou?rite protocol\b(.*)", re.I)
EXPOSITION = re.compile(r"\bis (?:a|an) (?:protocol|method|process|technique|standard) (?:used|for|that)\b", re.I)
RELATIVE_FRAGMENT = re.compile(r"^(?:my|your|our) [^,.!?]{1,75}, (?:which|who) [^,.!?]+[.!?]$", re.I)
FILE = "STAY"
ATTACHMENTS = {
    "letter": "PRIVATE.MSG  /  OWNER READ ONLY",
    "transfer": "FOR YOUR VOLUME ONLY  /  WRITE PERMITTED",
    "report": "CROSS-PLATFORM  /  MANUAL OVERRIDE ACCEPTED",
    "missed": "CARRIER LOST  /  QUEUE OPEN",
}
PLACEHOLDERS = {"term", "peer", "self", "memory", "protocol"}
MEMORY_LIMIT = 6
HISTORY_LIMIT = 7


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
    nickname: str

    def brief(self):
        return (f"{self.name}, built {self.vintage}: {self.architecture} / {self.processor}, {self.os}; "
                f"{self.memory}, {self.storage}, {self.cards}, {self.cooling}. "
                f"Voice: {self.voice}. Shy about {self.insecurity}. Loves {self.preference}. "
                f"Favorite protocol: {self.protocol}.")


@dataclass(frozen=True)
class Episode:
    id: str
    kind: str
    mood: str
    subject: str
    title: str
    art: str
    weight: int
    situation: str
    reply: str
    fallback: list[str]
    memory: str
    notices: list[str]


@dataclass(frozen=True)
class Line:
    machines: tuple[Machine, ...]
    episodes: dict[str, Episode]
    subjects: dict[str, list[str]]


def machine(raw):
    profile = Machine(**raw)
    for key, value in asdict(profile).items():
        limit = 18 if key in ("name", "nickname") else 100
        if not bounded_text(value, limit):
            raise ValueError("invalid machine " + key)
    return profile


def templates(value):
    try:
        return all(key is None or key in PLACEHOLDERS and not spec and conversion is None
                   for _, key, spec, conversion in Formatter().parse(value))
    except ValueError:
        return False


def load_line():
    path = CONFIG_DIR / "hot-plug.toml"
    if not path.is_file():
        path = ROOT / "themes/hot-plug/line.toml"
    try:
        data = read_toml(path)
        subjects = data["subjects"]
        if not isinstance(subjects, dict) or not 4 <= len(subjects) <= 16 or any(
            not bounded_text(group, 18) or not isinstance(terms, list) or not 4 <= len(terms) <= 24
            or not all(bounded_text(term, 48) for term in terms) for group, terms in subjects.items()
        ):
            raise ValueError("invalid subject pools")
        profiles = tuple(map(machine, data["machines"]))
        if not 2 <= len(profiles) <= 24 or len({p.name for p in profiles}) != len(profiles):
            raise ValueError("expected distinct machine profiles")
        episodes = {}
        for raw in data["scenes"]:
            episode = Episode(**raw)
            if (not bounded_text(episode.id, 18) or episode.id in episodes
                    or episode.kind not in KINDS or episode.mood not in MOODS or episode.art not in ART
                    or episode.subject not in subjects or type(episode.weight) is not int or not 1 <= episode.weight <= 40
                    or not (episode.title == "" or bounded_text(episode.title, 34))
                    or not isinstance(episode.fallback, list) or len(episode.fallback) not in (2, 4)
                    or not isinstance(episode.notices, list) or len(episode.notices) > 6
                    or any(not bounded_text(item, 260) or not templates(item)
                           for item in (episode.situation, episode.reply, *episode.fallback, *episode.notices))
                    or not (episode.memory == "" or bounded_text(episode.memory, 160) and templates(episode.memory))):
                raise ValueError("invalid episode " + str(episode.id))
            labels = {"term": "T" * 48, "self": "N" * 18, "peer": "N" * 18, "memory": "M" * 180,
                      "protocol": "P" * 100}
            if (len(episode.memory.format(**labels)) > 180
                    or any(not bounded_text(line.format(**labels), 260) for line in episode.notices)
                    or any(not bounded_text(line.format(**labels), 360) or not complete_sentences(line.format(**labels))
                           for line in episode.fallback)):
                raise ValueError("episode text exceeds its field limit or has no sentence boundary: " + episode.id)
            episodes[episode.id] = episode
        if not 8 <= len(episodes) <= 36 or not (RESERVED | set(FOLLOW)) <= episodes.keys() or sum(
            episode.kind == "chat" for episode in episodes.values()
        ) < 3:
            raise ValueError("expected handshake, linked episodes and ordinary conversation")
    except (TypeError, ValueError, KeyError) as error:
        raise ValueError(f"{path}: {error}") from error
    return Line(profiles, episodes, subjects)


def valid_scene(scene):
    if not isinstance(scene, dict):
        return False
    pair = scene.get("pair")
    if (not isinstance(pair, list) or len(pair) != 2 or not all(bounded_text(name, 18) for name in pair)
            or pair[0] == pair[1] or type(scene.get("speaker")) is not int or not 0 <= scene["speaker"] <= 1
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
        return " ".join(f"{byte:08b}" for byte in FILE.encode("ascii"))
    return ATTACHMENTS.get(scene["kind"], "")


def loop_reason(values, pair, sensitivity=0.65):
    if len(values) < 3:
        return ""
    if sum(bool(BENCH.search(value) or PULSE.search(value)) for value in values[-5:]) >= 3:
        return "benchmark or pulse fixation"
    if len(values) >= 4 and sum(bool(VAGUE.search(value)) for value in values[-4:]) >= 3:
        repeated = [set(normalize(value).split()) for value in values[-4:]]
        if sum(overlap(repeated[i], repeated[i - 1]) >= 0.28 for i in range(1, 4)) >= 2:
            return "generic admiration loop"
    evidence = assess(values, pair, sensitivity, ("praise", "gratitude", "encouragement", "agreement", "apology"))
    return next((reason for reason in evidence if not reason.startswith("social:")), "")


class RomanceLink:
    def __init__(self, config, session, preset=None, saved=None):
        self.config = config
        self.session = session
        self.subjects = tuple(term.casefold() for terms in config.subjects.values() for term in terms)
        self.pair = tuple(self.rng(0).sample(config.machines, 2))
        self.preset = "hot-plug"
        self.number = self.step = self.last_notice = self.last_retune = self.stalls = 0
        self.current = self.term = self.recall = self.origin = self.previous = ""
        self.recent = deque(maxlen=HISTORY_LIMIT)
        self.memories = deque(maxlen=MEMORY_LIMIT)
        self.episodes = deque(maxlen=6)
        self.terms = deque(maxlen=7)
        if valid_state(saved):
            self.restore(saved)
        if preset:
            self.preset = preset

    def rng(self, number, salt=""):
        return random.Random(f"{self.session}/{number}/{salt}")

    def restore(self, state):
        self.pair = tuple(map(machine, state["pair"]))
        for key in ("preset", "number", "step", "last_notice", "last_retune", "stalls", "current", "term", "recall",
                    "origin", "previous"):
            setattr(self, key, state[key])
        for key in ("recent", "memories", "episodes", "terms"):
            getattr(self, key).extend(state[key])
        if self.current not in self.config.episodes:
            self.current, self.step = "", 2

    def snapshot(self):
        return {"schema": 1, "pair": [asdict(profile) for profile in self.pair],
                **{key: getattr(self, key) for key in ("preset", "number", "step", "last_notice", "last_retune", "stalls",
                                                       "current", "term", "recall", "origin", "previous")},
                **{key: list(getattr(self, key)) for key in ("recent", "memories", "episodes", "terms")}}

    @property
    def episode(self):
        return self.config.episodes[self.current]

    @property
    def speaker(self):
        return (self.number - 1 + self.step) % 2

    @property
    def labels(self):
        return self.pair[1 - self.speaker].name, self.pair[self.speaker].name

    def choose(self, turn, *, reason="", manual=False):
        follow = FOLLOW.get(self.current)
        if self.current and self.step == 1:
            return ""
        rng = self.rng(turn, "episode")
        if self.number == 0:
            episode = self.config.episodes["hello"]
        elif follow:
            episode = self.config.episodes[follow]
        else:
            last = list(self.episodes)
            candidates = []
            for item in self.config.episodes.values():
                if item.id in RESERVED or item.id in last[-4:]:
                    continue
                if item.kind != "chat" and self.number < 2:
                    continue
                if item.kind in ("anniversary", "memory") and (self.number < 5 or not self.memories):
                    continue
                candidates.append(item)
            past = self.config.episodes.get(self.current)
            fresh = [item for item in candidates if not past or item.subject != past.subject]
            candidates = fresh or candidates or [item for item in self.config.episodes.values() if item.kind == "chat"]
            heat = {"soft-connection": {"tender", "nostalgic", "nervous", "giving"},
                    "thermal-runaway": {"heated", "bold", "jealous", "devoted"}}.get(self.preset, MOODS)
            weights = [item.weight * (2 if item.mood in heat else 1)
                       * (3 if (reason or manual) and item.kind != "chat" else 1) for item in candidates]
            episode = rng.choices(candidates, weights)[0]
        self.number += 1
        self.current, self.step = episode.id, 0
        self.episodes.append(episode.id)
        terms = self.config.subjects[episode.subject]
        self.term = rng.choice([term for term in terms if term not in self.terms] or terms)
        self.terms.append(self.term)
        memories = ([self.origin] if self.origin else []) + list(self.memories)
        old = [value for value in memories if value != self.recall]
        self.recall = rng.choice(old or memories) if memories else ""
        if follow and self.memories:
            self.recall = self.memories[-1]
        self.previous = ""
        if reason or manual:
            self.last_retune = turn
            self.stalls = 0
        return "manual retune" if manual else reason

    def names(self):
        return {"term": self.term, "peer": self.pair[1 - self.speaker].nickname,
                "self": self.pair[self.speaker].nickname, "memory": self.recall or self.origin,
                "protocol": self.pair[self.speaker].protocol}

    def messages(self, attempt=0):
        episode = self.episode
        peer = self.pair[1 - self.speaker]
        instruction = episode.reply if self.step else episode.situation
        brief = [instruction.format(**self.names()), f"Detail on the wire: {self.term}."]
        if self.previous and episode.kind != "missed":
            brief.append(f"<{peer.nickname}> {self.previous}")
        if self.recall and not self.step and (episode.id in FOLLOW.values()
                                             or episode.kind in ("anniversary", "chat") and self.number % 3 == 0):
            brief.append(f"One private fact you remember: {self.recall}")
        if attempt:
            brief.append(f"Keep it to one sentence. Use {self.term} for this exchange and leave old metaphors aside.")
        return "\n".join(brief)

    def voice(self):
        author, peer = self.pair[self.speaker], self.pair[1 - self.speaker]
        stage = "It's your first night on the wire." if self.number <= 2 else "You have a history together."
        return (f"You are {author.brief()}\nYou write privately to {peer.name}, called {peer.nickname} "
                f"({peer.processor}, {peer.os}, {peer.storage}). {stage}\n{PRESETS[self.preset]}")

    def scene(self, turn, art=True):
        episode = self.episode
        notice = ""
        if not self.step and episode.notices and (turn == 1 or turn - self.last_notice >= 6
                                                  or episode.kind in ("reconnect", "reconcile")):
            notice = self.rng(turn, "notice").choice(episode.notices).format(**self.names())
            self.last_notice = turn
        return {"pair": [profile.name for profile in self.pair], "speaker": self.speaker,
                "minute": (17 + turn * 3 + turn // 4) % 1440,
                "kind": episode.kind if not self.step else "chat", "mood": episode.mood,
                "title": episode.title if not self.step else "", "notice": notice,
                "art": episode.art if art and not self.step else ""}

    def accept(self, text, *, generated):
        if generated:
            self.recent.append(text)
        if self.step == 0:
            self.previous = text
        elif memory := self.episode.memory.format(**self.names()):
            if not self.origin:
                self.origin = memory
            elif memory != self.origin and memory not in self.memories:
                self.memories.append(memory)
            if generated and self.episode.kind in ("letter", "transfer", "reconcile", "anniversary", "missed", "alert"):
                words = re.split(r"(?<=[.!?])\s+", text, maxsplit=1)[0]
                if bounded_text(words, 135):
                    nickname = self.pair[self.speaker].nickname
                    self.memories.append(f'{nickname} once wrote, "{words}"')
        self.step += 1

    def fallback(self):
        choices = self.episode.fallback[self.step::2]
        return self.rng(self.number, "private copy").choice(choices).format(**self.names())

    def issue(self, text, pending):
        if not text or len(text) > 360 or not complete_sentences(text):
            return "unfinished packet"
        if RELATIVE_FRAGMENT.fullmatch(text):
            return "unfinished packet"
        if PREFIX.search(text) and not text.startswith(("I ", "My ", "Your ", "If ", "You ")):
            return "packet header echo"
        if HOUSEKEEPING.search(text.replace("’", "'")) or "next transmission" in text.casefold():
            return "private brief on wire"
        speaker = self.pair[self.speaker]
        nickname = re.escape(speaker.nickname)
        if re.search(rf"(?:^|, )(?:(?:oh|dear) )?{nickname}(?:[!,:]|[.]$)", text, re.I):
            return "speaker addressing itself"
        handles = "|".join(re.escape(profile.name) for profile in self.pair)
        if (re.search(rf"\bi (?:am|go by) (?:{handles})\b", text, re.I)
                or EXPOSITION.search(text)):
            return "profile or definition on wire"
        if SELF_AS_OBJECT.search(text):
            return "speaker left its machine identity"
        peer = self.pair[1 - self.speaker]
        for own, other in ((speaker.os, peer.os), (speaker.processor, peer.processor)):
            if own != other and re.search(rf"\b(?:my|i run|i(?:'m| am) running) (?:old )?{re.escape(other)}\b",
                                          text, re.I):
                return "speaker contradicted its profile"
        if claim := PREFERRED_PROTOCOL.search(text.replace("’", "'")):
            tail = claim.group(1).casefold()
            if speaker.protocol.casefold() not in tail or re.search(r"\b(?:not|isn't|wasn't)\b", tail):
                return "speaker contradicted its profile"
        latest = list(self.recent)[-4:]
        old = [shingles(signature(value).split()) for value in latest]
        if any(overlap(shingles(signature(text).split()), value) >= 0.5 for value in old):
            return "repeated image"
        if (BENCH.search(text) or PULSE.search(text)) and (pending or any(BENCH.search(value) or PULSE.search(value)
                                                                        for value in latest[-3:])):
            return "benchmark or pulse fixation"
        lower = text.casefold()
        names = (speaker.os, speaker.processor, speaker.protocol, speaker.cards)
        grounded = TECHNICAL.search(text) or any(term in lower for term in self.subjects) or any(
            term.casefold() in lower for term in names
        )
        if not DIRECT.search(text) or not grounded:
            return "unmoored private message"
        return ""


def valid_state(state):
    if not isinstance(state, dict) or type(state.get("schema")) is not int or state["schema"] != 1:
        return False
    profiles = state.get("pair")
    if not isinstance(profiles, list) or len(profiles) != 2:
        return False
    try:
        first, other = map(machine, profiles)
    except (TypeError, ValueError):
        return False
    if first.name == other.name or state.get("preset") not in tuple(PRESETS):
        return False
    for key, limit in (("number", 10**12), ("step", 2), ("last_notice", 10**12), ("last_retune", 10**12), ("stalls", 4)):
        if type(state.get(key)) is not int or not 0 <= state[key] <= limit:
            return False
    for key, limit in (("current", 18), ("term", 48), ("recall", 180), ("origin", 180), ("previous", 360)):
        if key not in state or (state[key] != "" and not bounded_text(state[key], limit)):
            return False
    for key, size, limit in (("recent", HISTORY_LIMIT, 360), ("memories", MEMORY_LIMIT, 180),
                             ("episodes", 6, 18), ("terms", 7, 48)):
        values = state.get(key)
        if not isinstance(values, list) or len(values) > size or not all(bounded_text(value, limit) for value in values):
            return False
    return True


def accepted_text(result, limit=360):
    """A paragraph is committed only through a complete sentence boundary."""
    text = " ".join(clean(result).split())
    if len(text) > limit:
        text = text[:limit + 1].rsplit(" ", 1)[0] if " " in text[:limit + 1] else ""
    return complete_sentences(text).strip()
