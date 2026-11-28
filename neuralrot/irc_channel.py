"""Local IRC channel simulation. Only channel state can issue protocol events."""

import random
import re
from collections import deque
from dataclasses import dataclass

from .settings import CONFIG_DIR, ROOT, read_toml
from .text import bounded_text, clean, complete_sentences, inline

SERVER = "irc.nullnet.invalid"
ROOM = "#elite"
NICK = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,13}")
KEY = re.compile(r"[a-z][a-z0-9-]{0,23}")
OPERATIONS = {"paste", "dcc", "mode", "action", "ping", "ops", "split", "kick", "flood",
              "collision", "notice", "part", "lurker"}
KINDS = {"chat", "join", "part", "quit", "nick", "kick", "mode", "topic", "action", "notice",
         "ping", "split", "netjoin", "dcc", "paste", "collision"}
PASTES = {
    "skull": ("     .-===-.", "    / o   o \\", "    |   ^   |", "     \\_###_/", "    RIVET.NFO"),
    "group": ("+----------------------+", "| R I V E T   /   NFO  |", "|     no crowbars      |", "+----------------------+"),
    "computer": ("  .----------.", "  | 64K OR   |", "  | GTFO     |", "  '----+-----'", "     __|__"),
}
BANDS = {"reaction": (1, 3), "short": (4, 12), "line": (6, 18), "rant": (14, 32)}
LENGTH_DISTRIBUTION = (("reaction", 25), ("short", 40), ("line", 25), ("rant", 10))
HISTORY = 10
MAX_TURN = 10**12
META = re.compile(
    r"\b(?:perhaps|let me|how can i|as an ai|happy to help|i appreciate|thank you|thanks for|"
    r"i understand|it(?:'s| is) nice|well done|great job|you(?:'re| are) (?:correct|right)|"
    r"both of you|as we know|in conclusion|feel free|keep up the good|you(?:'re| are) welcome|"
    r"fictional (?:scenario|irc)|pissed-off teenager|underground irc scrollback|example reply|"
    r"i can't (?:help|assist)|proper etiquette|you should be able|i'm not sure what|"
    r"respectful|without any harm)\b", re.I
)
FRAMING = re.compile(r"^(?:reply|assistant|user|example|someone|context|line|topic)\s*:", re.I)
POLITE_REPLY = re.compile(r"^(?:thanks|hello|i agree|agreed|well said|i apologize|good point)[.! ]*$", re.I)
OUTSIDE = re.compile(
    r"(?:\b(?:https?|ftp)://|\bwww\.|\b\d{1,3}(?:\.\d{1,3}){3}\b|"
    r"\b[a-z0-9-]+\.(?:com|net|org|edu|gov|io|ru|uk|onion)\b|"
    r"\b(?:ssh|sudo|curl|wget|nmap|netcat|powershell|bash|nc|python3?)\s+[-./\w]|"
    r"(?:\$\(|\x60|[;&|]{2}|^/)|\b(?:how to|step by step|scan (?:the|your)|"
    r"hack (?:into|their|his|her)|run this|execute this|use this command)\b|"
    r"\b(?:i(?:'ll| will)|we(?:'ll| will)|gonna) (?:kill|hurt|shoot|doxx?|swat|harm|find you)\b|"
    r"\b(?:fagg?ot|nigg(?:er|a)|kike|chink|retard(?:ed)?|trann(?:y|ies)|spic)\b)", re.I
)
LEAN = re.compile(r"^[\w'’ .,!?:;~()#%+&=\-]+$", re.UNICODE)
SHORT_REACTION = re.compile(r"(?:(?:a?ha){2,}h?a*|l[om]+l+|lmao+|rofl+|wtf+|stfu|rtfm|gtfo|"
                           r"owned|pwned|lame|bullshit|nope|nah|k)[.!?]*$", re.I)
FILLER = {"elite", "hacker", "hack", "hacking", "r00t", "1337", "h4x0r", "skills", "advanced", "system"}
STOP = set("the to a i u you your ur and is it its that this he she for in my on of with".split())


@dataclass(frozen=True)
class Person:
    id: str
    nick: str
    archetype: str
    voice: str
    client: str
    bias: str
    weight: int
    color: int
    slang: float
    caps: float
    rivals: list[str]
    reactions: list[str]


@dataclass(frozen=True)
class Topic:
    id: str
    subject: str
    claim: str
    rebuttal: str
    evidence: str
    sides: list[str]
    event: str
    jabs: list[str]


@dataclass(frozen=True)
class Culture:
    people: dict[str, Person]
    topics: dict[str, Topic]
    pools: dict[str, list[str]]


@dataclass(frozen=True)
class Line:
    actor: str
    band: str
    fallback: str
    brief: str
    example: tuple[str, str]
    grounding: str


def load_culture():
    path = CONFIG_DIR / "irc-wars.toml"
    if not path.is_file():
        path = ROOT / "themes/irc-wars/channel.toml"
    try:
        raw = read_toml(path)
        people = {}
        for data in raw["people"]:
            person = Person(**data)
            if (not KEY.fullmatch(person.id) or person.id in people or not NICK.fullmatch(person.nick)
                    or type(person.weight) is not int or not 1 <= person.weight <= 100
                    or type(person.color) is not int or not 0 <= person.color <= 255
                    or not all(type(rate) in (float, int) and 0 <= rate <= 1 for rate in (person.slang, person.caps))
                    or not all(bounded_text(value, 95) for value in (person.archetype, person.voice, person.client, person.bias))
                    or not text_pool(person.rivals, 1, 6, 14) or not text_pool(person.reactions, 2, 18, 100)):
                raise ValueError(f"invalid participant {person.id}")
            people[person.id] = person
        nicks = {person.nick.casefold() for person in people.values()}
        if (not 5 <= len(people) <= 8 or len(nicks) != len(people) or "op" not in people or "lurker" not in people
                or any(set(person.rivals) - nicks for person in people.values())):
            raise ValueError("expected distinct nicks, an op, a lurker and known rivals")
        topics = {}
        for data in raw["topics"]:
            item = Topic(**data)
            if (not KEY.fullmatch(item.id) or item.id in topics or item.event not in OPERATIONS
                    or not all(bounded_text(value, 105) for value in (item.subject, item.claim, item.rebuttal, item.evidence))
                    or not text_pool(item.sides, 2, 2, 30) or not text_pool(item.jabs, 3, 18, 130)):
                raise ValueError(f"invalid argument {item.id}")
            topics[item.id] = item
        if not 12 <= len(topics) <= 40:
            raise ValueError("expected 12–40 arguments")
        pools = raw["pools"]
        if not all(text_pool(pools[key], 4, 80, 110) for key in ("reactions", "proof", "insults", "notices", "quits", "jargon")):
            raise ValueError("invalid language pool")
        if not isinstance(pools["samples"], list) or not 4 <= len(pools["samples"]) <= 15 or not all(
            isinstance(example, str) and len(example.splitlines()) == 2 and
            all(bounded_text(line, 75) for line in example.splitlines()) for example in pools["samples"]
        ):
            raise ValueError("examples need exactly two lines")
    except (TypeError, KeyError, ValueError) as error:
        raise ValueError(f"{path}: {error}") from error
    return Culture(people, topics, pools)


def text_pool(value, low, high, width):
    return (isinstance(value, list) and low <= len(value) <= high
            and all(bounded_text(item, width) for item in value))


def pick_band(rng):
    bands, weights = zip(*LENGTH_DISTRIBUTION)
    return rng.choices(bands, weights)[0]


def tokens(text):
    return set(re.findall(r"[\w-]+", text.casefold())) - STOP


def critique(value, band, limited, brief="", recent=(), example=()):
    """IRC fragments can stop naturally. A hard cap still needs a finished unit."""
    raw = clean(value).strip()
    if "\n" in raw or not raw or len(raw) > 220 or not LEAN.fullmatch(raw):
        return "", "framing or empty line"
    if META.search(raw) or FRAMING.search(raw) or POLITE_REPLY.fullmatch(raw):
        return "", "assistant register"
    if OUTSIDE.search(raw):
        return "", "outside the fictional channel"
    text = " ".join(raw.split())
    if limited and not SHORT_REACTION.fullmatch(text):
        text = complete_sentences(text)
        if not text:
            return "", "unfinished at hard cap"
    count = len(text.split())
    maximum = BANDS[band][1]
    if count > maximum:
        return "", "overlong message"
    if any(text.casefold() == snippet.casefold().removeprefix("reply: ") for snippet in example):
        return "", "style example echo"
    words = tokens(text)
    if count <= 3 and len(text) <= 40:
        return text, ""
    if tokens(brief) and not (words - FILLER) & tokens(brief) and count > 7:
        return "", "generic boast without evidence"
    if text.casefold() in recent or count >= 6 and sum(
        len(words & tokens(old)) / max(1, len(words | tokens(old))) >= 0.68 for old in recent
    ) >= 2:
        return "", "repeated long line"
    return text, ""


class Channel:
    def __init__(self, culture, session, saved=None):
        self.culture = culture
        self.session = session
        self.nicks = {key: person.nick for key, person in culture.people.items()}
        roster = sorted(culture.people)
        starters = [key for key in ("kid", "unix", "warez", "troll") if key in roster]
        rng = self.rng(0)
        self.members = {"op", *rng.sample(starters, min(3, len(starters)))}
        self.members.update(rng.sample([key for key in roster if key not in self.members], 5 - len(self.members)))
        self.ops = {"op"}
        self.returning = {}
        self.modes = "+nt"
        self.current = self.lead = self.rival = self.last = self.incident = ""
        self.beat = self.round = self.pressure = 0
        self.old_topics = deque(maxlen=5)
        self.history = deque(maxlen=HISTORY)
        self.flood = ["", 0]
        self.dispute = False
        if valid_state(saved) and set(saved["nicks"]) == set(self.nicks) and saved["current"] in culture.topics:
            self.restore(saved)

    def rng(self, number, salt=""):
        return random.Random(f"{self.session}/{number}/{salt}")

    def restore(self, saved):
        self.nicks.update(saved["nicks"])
        self.members, self.ops = set(saved["members"]), set(saved["ops"])
        self.returning.update({key: tuple(value) for key, value in saved["returning"].items()})
        for name in ("modes", "current", "lead", "rival", "last", "beat", "round", "pressure", "dispute", "incident"):
            setattr(self, name, saved[name])
        self.flood = list(saved["flood"])
        self.old_topics.extend(saved["old_topics"])
        self.history.extend(map(tuple, saved["history"]))

    def snapshot(self):
        return {"schema": 1, "nicks": dict(self.nicks), "members": sorted(self.members), "ops": sorted(self.ops),
                "returning": {key: list(value) for key, value in self.returning.items()},
                "old_topics": list(self.old_topics), "history": [list(item) for item in self.history],
                "flood": list(self.flood),
                **{key: getattr(self, key) for key in ("modes", "current", "lead", "rival", "last",
                                                       "beat", "round", "pressure", "dispute", "incident")}}

    @property
    def topic(self):
        return self.culture.topics[self.current]

    def choose(self, rng, excluded=(), favorite=()):
        options = sorted(self.members - set(excluded)) or ["op"]
        weights = [self.culture.people[key].weight * (3 if key in favorite else 1) for key in options]
        return rng.choices(options, weights)[0]

    def fresh(self, pool, rng):
        recent = [text.casefold() for _, text in self.history]
        fresh = [line for line in pool if not any(line.casefold() in text for text in recent)]
        return rng.choice(fresh or pool)

    def packet(self, kind, body, actor="", target=""):
        assert not actor or actor in self.nicks
        packet = {"kind": kind, "body": body, "actor": actor, "nick": self.nicks.get(actor, ""),
                  "target": target, "is_op": actor in self.ops,
                  "color": self.culture.people[actor].color if actor else 0}
        if kind not in ("chat", "topic"):
            marker, lines = packet_lines(packet, art=False)
            self.incident = f"{marker} {lines[0]}"
        return packet

    def chat(self, actor, text):
        if actor not in self.members:
            raise ValueError("an absent nick cannot speak")
        value = inline(text)
        self.last = actor
        self.history.append((actor, value))
        return self.packet("chat", value, actor)

    def depart(self, kind, actor, turn, body, delay):
        if actor == "op" or actor not in self.members:
            raise ValueError("invalid channel departure")
        packet = self.packet(kind, body, actor, self.nicks["op"] if kind == "kick" else "")
        self.members.remove(actor)
        self.ops.discard(actor)
        self.returning[actor] = turn + delay, "join", kind == "kick"
        return packet

    def joins(self, turn):
        due = [key for key, (when, _, _) in sorted(self.returning.items()) if when <= turn]
        if not due:
            return None
        first = due[0]
        kind = self.returning[first][1]
        incoming = [key for key in due if self.returning[key][1] == "netjoin"] if kind == "netjoin" else [first]
        for key in incoming:
            _, _, renamed = self.returning.pop(key)
            self.members.add(key)
            if renamed and self.rng(turn, key).random() < 0.63:
                self.nicks[key] = self.free_nick(self.nicks[key].rstrip("_"), key)
        return self.packet(kind, ", ".join(self.nicks[key] for key in incoming), first)

    def free_nick(self, base, actor):
        # A returning nick can keep a single suffix for hours without growing the name.
        occupied = {nick.casefold() for key, nick in self.nicks.items() if key != actor}
        base = base[:10]
        for suffix in ("_", "2", "3", "4", "5", "6", "7", "8", "9"):
            option = base + suffix
            if option.casefold() not in occupied and option != self.nicks[actor]:
                return option
        raise ValueError("nickname namespace exhausted")

    def begin(self, rng):
        choices = sorted(self.culture.topics.keys() - set(self.old_topics))
        if not self.round:
            warmup = {"stolen-nfo", "dupe-disc", "kernel", "editors", "release", "disk"}
            choices = sorted(warmup & set(choices)) or choices
        self.current = rng.choice(choices)
        self.old_topics.append(self.current)
        self.round += 1
        self.beat = self.pressure = 0
        self.dispute = False
        self.incident = ""
        self.history.clear()
        match = {key for key in self.members if self.culture.people[key].bias == self.topic.sides[0]}
        self.lead = self.choose(rng, favorite=match | {"kid", "warez"})
        rivals = {key for key in self.members if (self.culture.people[key].nick in self.culture.people[self.lead].rivals
                                                  or self.culture.people[key].bias == self.topic.sides[1])}
        self.rival = self.choose(rng, (self.lead,), {"unix", "demo"} | rivals)
        return self.packet("topic", self.topic.subject + " / no lamers", "op")

    def event(self, event, turn, rng):
        involved = sorted(({self.lead, self.rival, self.last} & self.members) - {"op"})
        target = rng.choice(involved) if involved else self.choose(rng, ("op",))
        if event == "paste":
            if self.topic.id == "stolen-nfo":
                plate = "skull"
            elif self.topic.id == "demo":
                plate = "computer"
            else:
                plate = rng.choice(tuple(PASTES))
            return self.packet("paste", plate, target)
        if event == "dcc":
            return self.packet("dcc", "DISC14.ZIP" if self.topic.id == "dupe-disc" else "BEEP.NFO", target)
        if event in ("mode", "ops"):
            if self.dispute:
                subject = next(key for key in sorted(self.ops) if key != "op")
                self.ops.remove(subject)
                self.dispute = False
                return self.packet("mode", "-o " + self.nicks[subject], "op")
            if event == "ops":
                self.ops.add(target)
                self.dispute = True
                return self.packet("mode", "+o " + self.nicks[target], "op")
            self.modes = "+nt" if self.modes == "+nts" else "+nts"
            return self.packet("mode", "+s" if self.modes == "+nts" else "-s", "op")
        if event == "action":
            return self.packet("action", "puts the screenshot on a floppy labeled PROOF", target)
        if event == "split":
            missing = rng.sample(sorted(self.members - {"op"}), min(2, len(self.members) - 2))
            for actor in missing:
                self.members.remove(actor)
                self.ops.discard(actor)
                self.returning[actor] = turn + 4, "netjoin", False
            return self.packet("split", ", ".join(self.nicks[key] for key in missing), target=SERVER)
        if event == "flood":
            self.flood = [target, 3]
            return self.flood_line(turn)
        if event == "collision":
            desired = self.nicks[self.choose(rng, (target,))]
            renamed = self.free_nick(desired.rstrip("_"), target)
            self.nicks[target] = renamed
            return self.packet("collision", desired, target, renamed)
        if event in ("kick", "part", "ping"):
            reason = {"kick": "counts as proof", "part": "fine keep the damn screenshot", "ping": "Ping timeout"}[event]
            return self.depart(event, target, turn, reason, 5 if event == "kick" else 4)
        if event == "lurker":
            if "lurker" not in self.members and "lurker" not in self.returning:
                self.members.add("lurker")
                return self.packet("join", self.nicks["lurker"], "lurker")
            if "lurker" in self.members:
                return self.chat("lurker", rng.choice(self.topic.jabs))
        notice = "mirror log: " + self.topic.evidence if event == "notice" else rng.choice(self.culture.pools["notices"])
        return self.packet("notice", notice)

    def flood_line(self, turn):
        actor, count = self.flood
        if count:
            self.flood[1] -= 1
            return self.chat(actor, "k")
        self.flood = ["", 0]
        return self.depart("kick", actor, turn, "flood (k)", 5)

    def next(self, turn, *, manual=False, retune=False):
        rng = self.rng(turn)
        if due := self.joins(turn):
            return due
        if self.flood[0]:
            return self.flood_line(turn)
        if not self.current or manual or retune or self.beat >= 14:
            if self.dispute:
                return self.event("ops", turn, rng)
            return self.begin(rng)
        self.beat += 1
        lead, rival = (actor if actor in self.members else self.choose(rng) for actor in (self.lead, self.rival))
        if self.beat == 1:
            return self.chat(lead, self.topic.claim)
        if self.beat == 2:
            return self.chat(rival, self.topic.rebuttal)
        if self.beat == 5:
            return self.chat(rival, rng.choice(self.culture.pools["proof"]))
        if self.beat == 6:
            witness = self.choose(rng, (lead, rival), ("lurker", "demo", "unix"))
            return self.chat(witness, self.topic.evidence)
        if self.beat == 8:
            return self.event(self.topic.event, turn, rng)
        if self.beat == 9 and self.dispute:
            rival_op = next(key for key in sorted(self.ops) if key != "op")
            self.modes = "+nt" if self.modes == "+nts" else "+nts"
            return self.packet("mode", "+s" if self.modes == "+nts" else "-s", rival_op)
        if self.beat == 9 and self.topic.event == "lurker" and "lurker" in self.members and self.last != "lurker":
            return self.chat("lurker", "ur bnc is an away msg")
        if self.beat == 11 and self.dispute:
            return self.event("ops", turn, rng)
        if self.beat == 13 and self.round % 3 == 0:
            absent = sorted(self.nicks.keys() - self.members - self.returning.keys())
            if absent:
                actor = rng.choice(absent)
                self.members.add(actor)
                return self.packet("join", self.nicks[actor], actor)
            if self.round % 2:
                return self.depart("quit", self.choose(rng, ("op",), ("new", "troll")), turn,
                                   rng.choice(self.culture.pools["quits"]), 4)
            target = self.choose(rng, ("op",), (self.last,))
            old = self.nicks[target]
            self.nicks[target] = self.free_nick(old.rstrip("_"), target)
            return self.packet("nick", old, target, self.nicks[target])
        favorite = [self.last] if self.beat in (4, 10) else [lead, rival]
        actor = self.choose(rng, favorite=favorite)
        band = pick_band(rng)
        if self.beat in (3, 4) and rng.random() < 0.65:
            band = "reaction"
        if self.beat in (7, 9, 12) and (self.beat != 9 or self.round % 3):
            band = "line" if self.beat != 12 or self.round % 2 else "rant"
        person = self.culture.people[actor]
        if band == "reaction":
            pool = [*self.culture.pools["reactions"], *person.reactions]
            return self.chat(actor, self.style(rng.choice(pool), actor, rng))
        if self.beat in (4, 10) and band == "short":
            stock = self.fresh(self.culture.pools["insults"] + self.topic.jabs, rng)
            return self.chat(actor, self.style(stock, actor, rng))
        side = 0 if actor == lead else 1 if actor == rival else rng.randrange(2)
        stage = "A proof demand is coming." if self.beat < 5 else "The evidence is public. Use it or squirm."
        jargon = rng.choice(self.culture.pools["jargon"])
        recent = "\n".join(f"<{self.nicks[key]}> {value}" for key, value in list(self.history)[-5:])
        low, high = BANDS[band]
        brief = (f"#elite / {self.topic.subject}. Claim: {self.topic.claim}. Opponent: {self.topic.rebuttal}.\n"
                 f"{stage} " + (f"Evidence: {self.topic.evidence}. " if self.beat >= 6 else "") +
                 (f"Channel log: {self.incident}\n" if self.incident else "") +
                 f"Your side: {self.topic.sides[side]}. Optional slang: {jargon}.\n{recent}\n"
                 f"Reply as {self.nicks[actor]}, {low}–{high} words. Attack a specific line above.")
        jab = self.fresh(self.topic.jabs, rng)
        if band == "short":
            fallback = jab
        elif band == "rant":
            fallback = f"{jab}. {self.fresh(self.culture.pools['proof'], rng)}. {self.topic.evidence}."
        else:
            fallback = f"{jab}. {self.fresh(person.reactions, rng)}."
        sample = tuple(rng.choice(self.culture.pools["samples"]).splitlines())
        grounding = " ".join((self.topic.subject, self.topic.claim, self.topic.rebuttal,
                              self.topic.evidence if self.beat >= 6 else "", self.incident))
        return Line(actor, band, fallback, brief, sample, grounding)

    def style(self, text, actor, rng):
        person = self.culture.people[actor]
        if rng.random() < person.caps:
            return text.upper() if len(text) <= 90 else text
        text = text.lower()
        if rng.random() < person.slang:
            text = re.sub(r"\b(?:your|you|because|are)\b",
                          lambda m: {"your": "ur", "you": "u", "because": "cuz", "are": "r"}[m[0]], text)
            if len(text.split()) < 11:
                text = text.replace("'", "").rstrip(".")
        return text

    def scene(self, packet, turn):
        return {**packet, "minute": (2 * 60 + 31 + turn // 4) % 1440,
                "lag": 60 + self.rng(turn, "ping").randrange(980),
                "topic": self.topic.subject + " / no lamers", "modes": self.modes,
                "users": [[self.nicks[key], key in self.ops, self.culture.people[key].color]
                          for key in sorted(self.members, key=lambda key: (key not in self.ops, self.nicks[key].casefold()))]}


def packet_lines(scene, art=True):
    kind, body, nick, target = (scene[key] for key in ("kind", "body", "nick", "target"))
    if kind == "chat":
        return f"<{'@' if scene['is_op'] else ''}{nick}>", (body,)
    if kind == "paste":
        rows = PASTES[body] if art else ()
        return f"<{'@' if scene['is_op'] else ''}{nick}>", ("paste from the nfo:", *rows)
    if kind == "action":
        return "*", (f"{nick} {body}",)
    if kind == "notice":
        return "-rivetbot-", (body,)
    if kind == "dcc":
        return "-DCC-", (f"{nick} offers {body} (queued)",)
    if kind == "join":
        return "***", (f"{nick} ({nick}@dialup.nullnet.invalid) has joined {ROOM}",)
    messages = {
        "topic": f"{nick} changes topic to: {body}",
        "part": f"{nick} has left {ROOM} ({body})",
        "quit": f"{nick} has quit ({body})",
        "ping": f"{nick} has quit ({body})",
        "kick": f"{nick} was kicked by {target} ({body})",
        "mode": f"{nick} sets mode: {body}",
        "nick": f"{body} is now known as {target}",
        "collision": f"Nick {body} already in use. Client now known as {target}",
        "split": f"Netsplit {SERVER} / irc.backbone.invalid quits: {body}",
        "netjoin": f"Netsplit over, joins: {body}",
    }
    return "***", (messages[kind],)


def valid_scene(scene):
    if not isinstance(scene, dict):
        return False
    kind = scene.get("kind")
    if kind not in tuple(KINDS) or scene.get("modes") not in ("+nt", "+nts"):
        return False
    for key, high in (("minute", 1439), ("lag", 1200), ("color", 255)):
        if type(scene.get(key)) is not int or not 0 <= scene[key] <= high:
            return False
    for key, maxlen in (("actor", 24), ("nick", 14), ("target", 75), ("topic", 150), ("body", 220)):
        value = scene.get(key)
        if not (value == "" and key in ("actor", "nick", "target") or bounded_text(value, maxlen)):
            return False
    if type(scene.get("is_op")) is not bool or (kind == "paste" and scene["body"] not in PASTES):
        return False
    users = scene.get("users")
    if not isinstance(users, list) or not 1 <= len(users) <= 8:
        return False
    if any(not isinstance(user, list) or len(user) != 3 or not isinstance(user[0], str) or not NICK.fullmatch(user[0])
           or type(user[1]) is not bool or type(user[2]) is not int or not 0 <= user[2] <= 255 for user in users):
        return False
    if len({user[0].casefold() for user in users}) != len(users) or not any(user[1] for user in users):
        return False
    return kind not in ("chat", "action", "dcc", "paste") or [scene["nick"], scene["is_op"], scene["color"]] in users


def valid_state(state):
    if not isinstance(state, dict) or state.get("schema") != 1:
        return False
    nicks = state.get("nicks")
    if not isinstance(nicks, dict) or not 5 <= len(nicks) <= 8 or "op" not in nicks or any(
        not isinstance(key, str) or not KEY.fullmatch(key) or not isinstance(name, str) or not NICK.fullmatch(name)
        for key, name in nicks.items()
    ):
        return False
    if len(set(name.casefold() for name in nicks.values())) != len(nicks):
        return False
    for key in ("members", "ops"):
        values = state.get(key)
        if not text_pool(values, 1, 8, 24) or len(set(values)) != len(values) or not set(values) <= nicks.keys():
            return False
    if "op" not in state["ops"] or not set(state["ops"]) <= set(state["members"]):
        return False
    if state.get("modes") not in ("+nt", "+nts") or type(state.get("dispute")) is not bool:
        return False
    if len(state["ops"]) != 1 + state["dispute"]:
        return False
    queue = state.get("returning")
    if not isinstance(queue, dict) or set(queue) - nicks.keys() or set(queue) & set(state["members"]) or any(
        not isinstance(value, list) or len(value) != 3 or type(value[0]) is not int or not 1 <= value[0] <= MAX_TURN
        or value[1] not in ("join", "netjoin") or type(value[2]) is not bool for value in queue.values()
    ):
        return False
    for key, limit in (("beat", 14), ("round", MAX_TURN), ("pressure", 8)):
        if type(state.get(key)) is not int or not 0 <= state[key] <= limit:
            return False
    for key in ("lead", "rival", "last"):
        if not isinstance(state.get(key), str) or state[key] not in (*nicks, ""):
            return False
    if not bounded_text(state.get("current"), 24) or not text_pool(state.get("old_topics"), 1, 5, 24):
        return False
    if not (state.get("incident") == "" or bounded_text(state.get("incident"), 260)):
        return False
    history = state.get("history")
    if not isinstance(history, list) or len(history) > HISTORY or any(
        not isinstance(pair, list) or len(pair) != 2 or not isinstance(pair[0], str)
        or pair[0] not in nicks or not bounded_text(pair[1], 220) for pair in history
    ):
        return False
    flood = state.get("flood")
    return (isinstance(flood, list) and len(flood) == 2 and isinstance(flood[0], str)
            and (not flood[0] or flood[0] in state["members"] and flood[0] != "op")
            and type(flood[1]) is int and 0 <= flood[1] <= 3)
