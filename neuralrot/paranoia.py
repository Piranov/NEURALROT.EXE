"""The private mirror's scheduler, case archive and fictional voices."""
import random
import re
import time
from collections import Counter, deque
from dataclasses import asdict, dataclass, field, replace

from .backend import ModelMissing
from .engine import read_segment
from .rot import STOP, normalize, overlap, shingles, signature
from .settings import CONFIG_DIR, ROOT, read_toml
from .text import bounded_text

POOLS = ("objects", "phenomena", "organizations", "evidence", "objectives", "locations", "numbers", "years")
MAX_LEVEL = 8
MAX_CLOSED = 3

# Cooldown range, long-read cap, visual emphasis, and minimum time between items.
INTENSITIES = {
    "suspicious": ((7, 10), 92, 1, 1.30),
    "paranoid": ((4, 7), 128, 2, 1.0),
    "total-meltdown": ((3, 5), 170, 3, 0.75),
}
KINDS = ("reading", "banner", "intrusion", "board", "numbers", "calculation")
INSERT_WEIGHTS = ((45, 15, 16, 12, 12), (33, 31, 16, 10, 10), (24, 39, 17, 10, 10))
VOICE_NAMES = {
    "host": "THE BROADCASTER", "informant": "THE INFORMANT", "caller": "ANONYMOUS CALLER",
    "skeptic": "SKEPTICAL CALLER", "defector": "UNLISTED DEFECTOR", "intercept": "UNATTRIBUTED",
}

# No previous speech enters a new generation. The caller's evidence does.
PROMPTS = {
    "host": "You are a furious host on a pirate broadcast. Address the listeners and use the exhibit as proof. Put one short phrase in CAPS, then lower your voice. Be certain. Keep the odd detail intact. Use only places and offices named in the exhibit. No troubleshooting, headings or commentary.",
    "informant": "You are an anonymous fictional source on a pirate feed. Sound shaken and precise. Say what you saw, name the exhibit and add a concrete detail. Disagree with the host's certainty. Use only the invented names in the brief. No greetings or headings.",
    "caller": "You are a breathless caller to a fictional pirate station. Describe exactly what you saw. Give the named strange connection and a concrete detail, as eyewitness speech. Do not greet or agree with anybody. No real names, headings or explanations.",
    "skeptic": "You are a skeptical caller on a fictional pirate feed. Read the two incompatible facts aloud and dispute the host. Keep the contradiction exact. Don't explain it away or agree with anybody. No greetings, real names or headings.",
    "defector": "You are a defecting clerk leaking a file from an invented office. Give the office, its secret objective, and a material trace, in clipped terms. Sound afraid of being recognized. No real names, headings or editorial comments.",
    "intercept": "You are a damaged piece of testimony from an invented pirate feed. State the exact exhibit and one cryptic observation in two short sentences. Break off without a sign-off. No real names or headings.",
}
EXAMPLES = {
    "host": ("Exhibit: 31 umbrella hooks have the same nick as a duplicate sunrise. The Chair Authority leases the horizon. Demand an answer.",
             "WATCH THE SKY. Thirty-one umbrella hooks carry the same notch as the second sunrise. The Chair Authority is renting the horizon back to us, and you've been paying for it since breakfast."),
    "source": ("Exhibit: a depot ticket has 14 holes. The 14th hole is tomorrow. Read it as a source on a private line.",
               "I held the ticket up to the depot lamp. Yesterday it had thirteen holes. Today I can see tomorrow through the fourteenth."),
    "skeptic": ("The register says ZERO lamps, but five numbered lamps were signed in yesterday. Challenge both counts.",
                "Stop the tape. It says zero lamps on the cover and five received yesterday on page two. Which total did you count?"),
    "defector": ("The Registry of Spare Sunsets bought twelve queue tickets dated next Thursday. Leak the objective: to seize the evening.",
                 "I signed the twelve tickets. They were dated next Thursday. The Registry of Spare Sunsets had already purchased the evening."),
}
MUNDANE = re.compile(
    r"\b(?:troubleshoot(?:ing)?|unplug (?:it|the|your)|plug (?:it|the|your).{0,36}back in|"
    r"replace (?:the|your) batter(?:y|ies)|check (?:the|your) (?:power supply|wiring|manual)|"
    r"contact (?:a|the|your) (?:technician|manufacturer|customer service)|"
    r"normal wear and tear|faulty (?:thermostat|compressor|wiring)|"
    r"as an ai|communication guidelines|here(?: is|'s) (?:a|the|your) (?:script|response)|"
    r"i agree with you|happy to help|reasonable explanation|indicating an alteration in context|"
    r"you should get rid of it|tell your listeners|our expert can explain|i can only speculate|"
    r"invented organization|fictional (?:case|office|organization))\b", re.I,
)
HEDGES = re.compile(r"\b(?:perhaps|might|maybe|possibly|probably|i am not sure|we should investigate|could be suspicious)\b", re.I)
BRIEF_MARKERS = re.compile(r"(?im)^\s*(?:prior exhibit|past exhibit|suspected operation|archive match|format|delivery):")
REAL_REFERENCES = re.compile(
    r"\b(?:Washington|White House|Pentagon|London|New York|Los Angeles|Moscow|Berlin|Paris|Beijing|"
    r"United States|United Kingdom|European Union|United Nations|Russia|China|America|"
    r"(?-i:CIA|FBI|NATO|MI5|MI6|NSA|KGB))\b", re.I,
)
STAGE_VOICES = (
    ("host",), ("informant",), ("caller", "host"), ("host",),
    ("defector", "informant", "intercept"), ("host",), ("skeptic",), ("host",),
)
FORMATS = {
    "host": ("PIRATE BROADCAST", "BREAKING ALERT", "EMERGENCY TRANSMISSION", "OPEN MICROPHONE", "BBS THREAD"),
    "informant": ("SOURCE ON THE LINE", "LEAKED CLASSIFIED DOCUMENT", "WHISTLEBLOWER TESTIMONY"),
    "caller": ("ANONYMOUS CALL", "LIVE WITNESS TAPE", "BBS WITNESS THREAD"),
    "skeptic": ("CHALLENGE CALL", "CONTRADICTORY EVIDENCE", "DISPUTED DOSSIER"),
    "defector": ("REDACTED MEMO", "UNSIGNED DOSSIER", "DEFECTOR RECORDING"),
    "intercept": ("INTERCEPTED TESTIMONY", "DAMAGED CARRIER"),
}


@dataclass(frozen=True)
class Network:
    intensity: str
    pools: dict
    banners: dict
    warnings: tuple


def load_network(intensity=None):
    try:
        data = read_toml(ROOT / "themes" / "paranoia" / "network.toml")
        override = CONFIG_DIR / "paranoia.toml"
        if override.is_file():
            changed = read_toml(override)
            for key in ("network", "pools", "warnings"):
                if key in changed:
                    changed[key] = data[key] | changed[key]
            data.update(changed)
        mode = intensity or data["network"]["intensity"]
        if mode not in INTENSITIES:
            raise ValueError("unknown intensity")
        pools = {key: data["pools"][key] for key in POOLS}
        for key, values in pools.items():
            if not isinstance(values, list) or not 4 <= len(values) <= 96:
                raise ValueError(f"pool {key} needs 4–96 entries")
            if key in ("numbers", "years"):
                if any(type(value) is not int or not 1 <= value <= 9999 for value in values):
                    raise ValueError(f"invalid number in {key}")
            elif any(not bounded_text(value, 70) for value in values):
                raise ValueError(f"invalid text in {key}")
            if len(set(values)) != len(values):
                raise ValueError(f"duplicate entry in {key}")
        banners = {item["text"]: item["weight"] for item in data["banners"]}
        warnings = data["warnings"]["messages"]
        if not 3 <= len(banners) <= 64 or any(not bounded_text(text, 100) or type(weight) is not int
                                            or not 1 <= weight <= 100 for text, weight in banners.items()):
            raise ValueError("provide 3–64 weighted banners")
        if not isinstance(warnings, list) or not 3 <= len(warnings) <= 64 or any(
            not bounded_text(text, 100) for text in warnings
        ):
            raise ValueError("provide 3–64 warning messages")
        return Network(mode, pools, banners, tuple(warnings))
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"invalid PARANOIA.NET configuration: {error}") from error


def valid_feed(scene):
    return (isinstance(scene, dict) and scene.get("kind") in KINDS
            and bounded_text(scene.get("title"), 64)
            and (scene.get("voice") == "" or scene.get("voice") in VOICE_NAMES.values())
            and type(scene.get("case")) is int and 1 <= scene["case"] <= 10**15
            and type(scene.get("level")) is int and 0 <= scene["level"] <= MAX_LEVEL
            and type(scene.get("heat")) is int and 1 <= scene["heat"] <= 3
            and type(scene.get("number")) is int and 1 <= scene["number"] <= 9999
            and type(scene.get("year")) is int and 1 <= scene["year"] <= 9999
            and isinstance(scene.get("nodes"), list) and len(scene["nodes"]) == 4
            and all(bounded_text(node, 70) for node in scene["nodes"])
            and bounded_text(scene.get("place"), 70)
            and (scene.get("archive_link", "") == "" or bounded_text(scene["archive_link"], 160))
            and isinstance(scene.get("art"), str)
            and (not scene["art"] or re.fullmatch(r"[a-z-]{1,24}", scene["art"]) is not None))


def feed_heading(scene):
    voice = f" // {scene['voice']}" if scene["voice"] else ""
    return f"[C-{scene['case']:04d}/{scene['level']}] {scene['title']}{voice}"


def feed_slug(scene):
    title = scene["title"]
    marker = f"{scene['number']:04d}"
    if scene.get("archive_link"):
        return f"ARCHIVE MATCH / {scene['archive_link']}"
    if any(word in title for word in ("MEMO", "DOSSIER", "DOCUMENT")):
        return f"EXHIBIT {marker} / ORIGIN [REDACTED]"
    if "BBS" in title:
        return f">> THREAD {marker} / PRIVATE MIRROR"
    if title in ("INTERCEPTED TESTIMONY", "DAMAGED CARRIER"):
        return "TRANSCRIPT / SOURCE WITHHELD / PARTIAL SIGNAL"
    return ""


@dataclass
class Case:
    serial: int
    object: str
    linked: str
    phenomenon: str
    organization: str
    front: str
    source: str
    counter: str
    objective: str
    place: str
    number: int
    year: int
    return_to: str = ""
    level: int = 0
    exhibits: list = field(default_factory=list)

    @classmethod
    def restore(cls, raw):
        if not isinstance(raw, dict):
            return None
        try:
            case = cls(**raw)
        except TypeError:
            return None
        if (type(case.serial) is not int or not 1 <= case.serial <= 10**15
                or type(case.level) is not int or not 0 <= case.level <= MAX_LEVEL
                or any(type(value) is not int or not 1 <= value <= 9999 for value in (case.number, case.year))
                or not isinstance(case.exhibits, list) or len(case.exhibits) > MAX_LEVEL):
            return None
        for key, value in raw.items():
            if key in ("serial", "level", "number", "year", "exhibits"):
                continue
            if not bounded_text(value, 160) and (key != "return_to" or value != ""):
                return None
        if any(not isinstance(item, dict) or item.keys() != {"id", "fact", "kind"}
               or any(not bounded_text(item[key], 520) for key in item) for item in case.exhibits):
            return None
        return case

    def scene(self, kind, title, voice, art, heat):
        return {"kind": kind, "title": title, "voice": VOICE_NAMES.get(voice, ""),
                "case": self.serial, "level": self.level, "heat": heat, "number": self.number, "year": self.year,
                "nodes": [self.object, self.linked, self.organization, self.exhibits[-1]["kind"] if self.exhibits else self.source],
                "place": self.place, "art": art,
                "archive_link": self.return_to if kind == "reading" and self.level in (1, 6) else ""}


@dataclass(frozen=True)
class Reading:
    level: int
    voice: str
    title: str
    exhibit: str
    source: str
    fact: str
    angle: str
    wire_copy: str
    anchors: tuple
    art: str = ""
    long: bool = False

    def messages(self, case, heated):
        size = "Build a rising monologue in 3–5 sentences. Close with a warning." if self.long else "Use 1–2 short sentences."
        heat = " Use a SHORT outburst, then contrast it with a quiet detail." if heated and self.voice == "host" else ""
        prompt = f"{PROMPTS[self.voice]} {size}{heat}"
        example, copy = EXAMPLES.get(self.voice, EXAMPLES["source"])
        previous = f"\nPrior exhibit: {case.exhibits[-1]['fact']}" if case.exhibits and self.level in (3, 7, 8) else ""
        objective = f"\nSuspected operation: {case.objective}." if self.level >= 4 else ""
        revived = f"\nArchive match: {case.return_to}." if case.return_to and self.level in (1, 6) else ""
        format_ = self.title.replace("BREAKING ALERT", "LIVE RADIO")
        brief = (f"Exhibit {self.exhibit} ({self.source}): {self.fact}{previous}{objective}{revived}"
                 f"\nFormat: {format_}. Delivery: {self.angle}")
        return [{"role": "system", "content": prompt}, {"role": "user", "content": example},
                {"role": "assistant", "content": copy}, {"role": "user", "content": brief}]


class Conspiracy:
    def __init__(self, config, session, retained=()):
        self.config = config
        self.session = session
        self.cooldown, self.long_limit, self.heat, self.pace = INTENSITIES[config.intensity]
        self.archive = deque(maxlen=MAX_CLOSED)
        self.readings = deque(maxlen=8)
        self.announced = deque(maxlen=2)
        self.case = None
        self.next_insert = 1
        if retained:
            last = retained[-1]
            self.restore(last.get("world", {}).get("paranoia"), last["turn"])
        for record in retained:
            if record.get("case_feed", {}).get("kind") == "reading":
                self.readings.append(record["text"])

    def restore(self, raw, turn):
        self.next_insert = turn + 1
        if not isinstance(raw, dict):
            return
        self.case = Case.restore(raw.get("case"))
        history = raw.get("archive")
        if isinstance(history, list):
            for item in history[-MAX_CLOSED:]:
                if case := Case.restore(item):
                    self.archive.append(case)
        due = raw.get("next_insert")
        if type(due) is int and 1 <= due <= turn + 10:
            self.next_insert = due
        announced = raw.get("announced")
        if isinstance(announced, list):
            self.announced.extend(text for text in announced[-2:] if bounded_text(text, 100))

    def snapshot(self):
        return {"paranoia": {"case": asdict(self.case), "archive": [asdict(case) for case in self.archive],
                              "next_insert": self.next_insert, "announced": list(self.announced)}}

    def random(self, number, salt="case"):
        return random.Random(f"{self.session}/mirror/{salt}/{number}")

    def ensure_case(self, turn):
        if self.case and self.case.level < MAX_LEVEL:
            return
        if self.case:
            self.archive.append(replace(self.case, exhibits=self.case.exhibits[-2:]))
        rng = self.random(turn)
        pools = self.config.pools
        used = {case.object for case in self.archive} | {case.linked for case in self.archive}
        objects = [item for item in pools["objects"] if item not in used] or pools["objects"]
        primary = rng.choice(objects)
        linked = rng.choice([obj for obj in pools["objects"] if obj != primary])
        number = rng.choice(pools["numbers"])
        revive = bool(self.archive) and (len(self.archive) >= 2 and (self.archive[-1].serial % 2 == 0 or rng.random() < 0.25))
        archived = rng.choice(tuple(self.archive)) if revive else None
        source, counter = rng.sample(pools["evidence"], 2)
        organization, front = rng.sample(pools["organizations"], 2)
        self.case = Case(
            serial=self.archive[-1].serial + 1 if self.archive else 1,
            object=primary, linked=linked, phenomenon=rng.choice(pools["phenomena"]),
            organization=organization, front=front, source=source, counter=counter,
            objective=rng.choice(pools["objectives"]), place=rng.choice(pools["locations"]),
            number=archived.number if archived else number, year=rng.choice(pools["years"]),
            return_to=f"C-{archived.serial:04d} / {archived.object} / marker {archived.number}" if archived else "",
        )

    def reading(self, turn, attempt=0):
        case = self.case
        level = case.level + 1
        rng = self.random(turn, f"reading-{attempt}")
        obj, link, num, place = case.object, case.linked, case.number, case.place
        org, front, goal, phen = case.organization, case.front, case.objective, case.phenomenon
        voice = rng.choice(STAGE_VOICES[level - 1])
        source = case.source if level < 7 else case.counter
        contradicted = case.exhibits[-1]["kind"] if level == 8 and case.exhibits else case.counter
        if attempt:
            source = rng.choice([item for item in self.config.pools["evidence"] if item not in (case.source, case.counter)])
            if voice != "host" and level != 7:
                voice = "caller" if voice != "caller" else "defector"
        exhibit = f"{case.serial:04d}-{level}{'B' if attempt else 'A'}"
        facts = (
            (f"{num} {obj} at {place} all coincide with {phen}.",
             "Warn listeners that the number is deliberate. Leave the culprit unnamed until the file is opened.",
             f"Listen to me. The count at {place} is {num} {obj}, and every one marks {phen}. That's deliberate."),
            (f"A {source} dated {case.year} shows exactly {num} marks beside {obj} at {place}. The label was changed from TEST to PUBLIC.",
             "Describe what was altered on the exhibit. Act like the line might go dead.",
             f"I found a {source} dated {case.year}. It shows {num} marks beside {obj}. The word TEST has been scratched out. PUBLIC is underneath it."),
            (f"The mark {num} on the {obj} also appears on {link} during {phen}.",
             "Read the number aloud and draw a loud, implausible connection between the two objects.",
             f"Same count on the {obj} and on the {link}. {num} on both. You're telling me that just HAPPENS when there's {phen}?"),
            (f"The {org} received the numbered {source} about {obj} and filed an invoice for permission to {goal}.",
             "Name the invented organization and sell the invoice as proof of its hidden program.",
             f"The {org} put a price on permission to {goal}. I have the invoice for the {obj}. THEY PUT IT IN WRITING."),
            (f"The {front} stamped the {source} 'DUPLICATE ORIGINAL' and billed the {org} for {num} shipments of {link}.",
             "Leak the conflicting stamp and billing entry like a scared former clerk. Mention either the shipments or the billing entry.",
             f"I processed those {num} shipments of {link} myself. The {front} stamped the {source} DUPLICATE ORIGINAL. The {org} paid both invoices."),
            (f"Every shipment of {link} from the {front} duplicates the {num} mark on {obj}. Its delivery grid matches {phen}. The hidden aim is to {goal}.",
             "Escalate the case to a citywide scheme using both objects. Tell listeners what the objects are being made to do.",
             f"Look at the {link}. Every crate repeats {num}, the same mark I found on the {obj}. The {front} moved the whole grid into our homes. They're using it to {goal}. That's why the label says PUBLIC."),
            (f"The {source} lists ZERO {obj} at {place}, but the same document records {num} of them arriving {case.year}. The {org} denies the record exists.",
             "Read ZERO and the recorded count, then tell the host that those facts cannot both be true.",
             f"Read it yourself. ZERO {obj} at {place}. Turn to the arrival register and there are {num} entries dated {case.year}. The {org} denies the page exists. Which count are you broadcasting?"),
            (f"The {org} calls the {contradicted} a fake; the {front} billed for {num} copies of that same denial. Its invoice is stamped with {case.year}, before the original dispatch.",
             "Take the contradiction as proof that suppression was ordered in advance. Finish on an unresolved warning.",
             f"They denied the {contradicted}. Then the {front} billed for {num} copies of the denial in {case.year}. BEFORE THE DISPATCH. The {org} registered both versions because suppression is part of the order. Save whichever copy they haven't sent you yet."),
        )
        fact, angle, wire_copy = facts[level - 1]
        if level == 2 and case.serial % 3 == 2:
            fact = f"The {source} dated {case.year} puts {num} numbered {obj} at {place} in reverse order. The first mark is on the last one."
            angle = "Read the backward inventory as an eyewitness and give the exact count."
            wire_copy = f"The {source} counts {num} {obj} at {place}. I watched the numbers go backwards. The first mark was on the last one."
        elif level == 2 and case.serial % 3 == 0:
            fact = f"A {source} recovered at {place} has {num} cutouts shaped like {obj}. The missing pieces were filed separately in {case.year}."
            angle = "Read the evidence as a shaken witness. Give the count and say where the missing pieces went."
            wire_copy = f"I held the {source} up to the light at {place}. There were {num} cutouts shaped like {obj}. Somebody filed the missing pieces in {case.year}."
        elif level == 5 and case.serial % 2 == 0:
            fact = f"The {front} stamped the {source} 'RETURN AFTER DELETION' and charged the {org} for {num} unused serial numbers engraved on {link}."
            angle = "Leak the stamped return instruction and describe what was actually billed."
            wire_copy = f"The stamp on the {source} says RETURN AFTER DELETION. I signed for {num} unused numbers engraved on {link}. The {front} billed the {org} for all of them."
        if attempt:
            fact += f" A second source on the mirror has supplied the {source} and circled {num} in red."
            angle += " Lead with the newly supplied document and the red number."
        title = rng.choice(FORMATS[voice])
        anchors = {1: (obj,), 3: (obj, link), 4: (org,), 6: (obj, link), 7: (obj,)}.get(level, ())
        art = {2: "redacted", 3: "board", 4: "seal", 5: "fingerprint", 6: "board", 7: "map", 8: "timeline"}.get(level, "")
        if level == 1 and rng.random() < 0.62:
            art = rng.choice(("eye", "pyramid", "camera", "antenna"))
        elif level in (2, 5) and rng.random() < 0.5:
            art = rng.choice(("barcode", "silhouette", "hex", "dish", "saucer", "orbit", "glyph"))
        elif level == 6 and self.heat == 1:
            art = "network"
        return Reading(level, voice, title, exhibit, source, fact, angle, wire_copy, anchors, art,
                       voice == "host" and (level == 6 or level == 8 and self.heat == 3))

    def insert(self, turn, manual=False):
        if turn < self.next_insert and not manual:
            return None
        self.next_insert = turn + self.random(turn, "cooldown").randint(*self.cooldown)
        rng = self.random(turn, "insert")
        modes = ("banner", "intrusion", "board", "numbers", "calculation")
        if turn == 1:
            return "banner", "UNAUTHORIZED BROADCAST", "eye", "THE TRUTH IS LEAKING."
        kind = "intrusion" if manual else rng.choices(modes, weights=INSERT_WEIGHTS[self.heat - 1])[0]
        if kind == "banner":
            selected = {text: weight for text, weight in self.config.banners.items() if text not in self.announced}
            text = rng.choices(tuple(selected), weights=tuple(selected.values()))[0]
            title, art = "MIRROR NOTICE", "pyramid"
        elif kind == "intrusion":
            choices = [text for text in self.config.warnings if text not in self.announced]
            text = rng.choice(choices or self.config.warnings)
            title, art = "LINK COMPROMISED", "interference"
        elif kind == "board":
            title, art, text = "NEW EVIDENCE ADDED", "board", "Cross-reference entered. Do not remove the original."
        elif kind == "numbers":
            num = self.case.number
            groups = [f"{num:04d}"] + [f"{rng.randrange(10000):04d}" for _ in range(7)]
            text = "  ".join(groups[:4]) + "\n" + "  ".join(groups[4:])
            title, art = "UNLISTED FREQUENCY", "numbers"
        else:
            title, art, text = "MATHEMATICAL EVIDENCE", "calculation", "THINK ABOUT IT."
        if kind in ("banner", "intrusion"):
            self.announced.append(text)
        return kind, title, art, text

    def issue(self, text, reading, rot=True):
        words = normalize(text).split()
        if BRIEF_MARKERS.search(text):
            return "internal brief leaked"
        if REAL_REFERENCES.search(text):
            return "reference outside the case"
        if len(words) < 8 or MUNDANE.search(text) or text.startswith(("#", "**")):
            return "mundane or editorial reading"
        if not rot:
            return ""
        if len(HEDGES.findall(text)) >= 2:
            return "disbelief without an accusation"
        if reading.level == 7 and not re.search(r"\b(?:zero|0|none|no)\b", text, re.I):
            return "contradiction suppressed"
        concrete = set(words) - STOP
        if len(concrete & (set(normalize(reading.fact).split()) - STOP)) < 2:
            return "exhibit lost"
        if any(not concrete.intersection(normalize(anchor).split()) for anchor in reading.anchors):
            return "case connection dropped"
        openings = 0
        for previous in self.readings:
            old = normalize(previous).split()
            if overlap(shingles(words), shingles(old)) >= 0.43:
                return "repeated accusation"
            openings += signature(" ".join(old[:7])) == signature(" ".join(words[:7]))
        if openings >= 2:
            return "rhetorical loop"
        return ""

    def accept(self, reading, text):
        self.case.level = reading.level
        self.case.exhibits.append({"id": reading.exhibit, "fact": reading.fact[:520], "kind": reading.source})
        self.readings.append(text)


def paranoia_live(theme, settings, backend, archive, view, session, turns, retained, deadline, network):
    conspiracy = Conspiracy(network, session, retained)
    previous = retained[-1] if retained else None
    turn = previous["turn"] if previous else 0
    start = time.monotonic() - (previous["elapsed"] if previous else 0)
    end = turn + turns if turns else float("inf")
    failures = 0
    while turn < end and time.monotonic() < deadline:
        turn += 1
        conspiracy.ensure_case(turn)
        case = conspiracy.case
        began = time.monotonic()
        prompt, metrics, diagnostics = "", {}, Counter()
        if interruption := conspiracy.insert(turn, manual=view.take_fracture()):
            kind, title, art, text = interruption
            voice, idle = "", 0
        else:
            kind, text = "reading", None
            for attempt in range(2):
                reading = conspiracy.reading(turn, attempt)
                messages = reading.messages(case, conspiracy.heat > 1)
                prompt = messages[-1]["content"]
                token_limit = conspiracy.long_limit if reading.long else 62 + 8 * conspiracy.heat
                event, value = read_segment(backend, view, messages, ("PRIVATE LINE", VOICE_NAMES[reading.voice]),
                                            attempt, token_limit=token_limit)
                if event == "missing":
                    raise ModelMissing(value)
                if event == "error":
                    diagnostics["receiver unavailable"] += 1
                    failures += 1
                    if backend.private and failures % 3 == 0:
                        backend.close()
                    break
                failures = 0
                issue = value if event == "rejected" else conspiracy.issue(value, reading, settings.rot_enabled)
                if not issue:
                    text, metrics = value, backend.stats
                    if event == "trimmed":
                        diagnostics["trimmed cutoff"] += 1
                    break
                diagnostics[issue] += 1
                if time.monotonic() >= deadline:
                    return
            if text is None:
                text = reading.wire_copy
                diagnostics["local exhibit copy"] += 1
            title, voice, art = reading.title, reading.voice, reading.art
            conspiracy.accept(reading, text)
            idle = (time.monotonic() - began) * (1 / settings.duty_cycle - 1)
            if failures:
                idle = max(idle, min(30, 2 ** min(5, failures - 1)))

        scene = case.scene(kind, title, voice, art if settings.procedural else "", conspiracy.heat)
        aired = round(time.monotonic() - start, 3)
        record = {
            "version": 1, "id": session, "turn": turn, "theme": theme.snapshot(), "model": settings.model,
            "role": "explorer" if voice == "host" else "system", "format": theme.presentation, "cue": "",
            "text": text, "input": prompt, "started": aired, "elapsed": aired, "case_feed": scene,
            "world": conspiracy.snapshot(), "metrics": metrics, "diagnostics": dict(diagnostics),
            "presentation": {"observe": settings.mode == "observe", "typing_ms": settings.typing_ms, "glitch_chance": 0.0},
        }
        view.begin(record["role"], scene["voice"], "", record)
        view.target(text)
        view.drain()
        record["elapsed"] = round(time.monotonic() - start, 3)
        archive.append(record)
        view.commit(record)
        if turn < end:
            delay = max(idle, settings.pause * (conspiracy.pace if kind == "reading" else 1.4))
            view.wait(max(0, min(delay, deadline - time.monotonic())))
