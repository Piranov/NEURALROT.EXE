"""Procedural programming and local voice for Radio Novograd."""
import queue
import random
import re
import time
from collections import Counter, deque
from dataclasses import dataclass
from string import Formatter

from .backend import ModelMissing
from .engine import generation, instruction_spans
from .novograd_art import catalog
from .rot import STOP, normalize, overlap, shingles
from .settings import CONFIG_DIR, ROOT, SLUG, read_toml
from .text import clean

IDENT = "*** MAY NOVOGRAD PROSPER FOR ANOTHER 1000 YEARS ***"
GENERIC = re.compile(
    r"\b(?:it has been officially decreed|please note|all updates will adhere|communication guidelines|"
    r"ensur(?:e|ing) (?:accuracy|clarity|compliance)|(?:accuracy|clarity) of (?:this|the) (?:message|broadcast)|"
    r"as requested|here is (?:a|your) (?:broadcast|bulletin)|fictional (?:city|country|broadcast)|"
    r"humorous|the absurdity|i hope|the dispatch you've just heard|as i speak|"
    r"demonstrates not only|an important directive regarding|this announcement, while)\b", re.I,
)
PAPERWORK = re.compile(r"\b(?:forms?|procedures?|regulations?|guidelines?|compliance|paperwork)\b", re.I)
SPECIAL = ("ceremonial", "identity", "programme", "technical", "numbers", "archival")


def bounded_text(value, maximum):
    return isinstance(value, str) and 0 < len(value) <= maximum and clean(value) == value and "\n" not in value


@dataclass(frozen=True)
class StationConfig:
    ascii: bool
    frequency: int
    ident_min: int
    ident_max: int
    vocabulary: dict
    programs: dict
    stories: dict
    slogans: dict


def load_station():
    bundled = ROOT / "themes" / "novograd" / "station.toml"
    override = CONFIG_DIR / "novograd.toml"
    try:
        base = read_toml(bundled)
        if override.is_file():
            user = read_toml(override)
            for name in ("station", "canon", "radio_lore"):
                if name in user:
                    user[name] = base[name] | user[name]
            base.update(user)
        return parse_station(base)
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"invalid Radio Novograd schedule: {error}") from error


def parse_station(data):
    station = data["station"]
    ascii_only = station["ascii"]
    frequency = station["frequency"]
    ident_min, ident_max = station["ident_min"], station["ident_max"]
    if (type(ascii_only) is not bool or type(frequency) is not int or not 100 <= frequency <= 30000
            or type(ident_min) is not int or type(ident_max) is not int or not 3 <= ident_min <= ident_max <= 24):
        raise ValueError("invalid station frequency, identity interval, or ASCII flag")
    vocabulary = data["canon"] | data["radio_lore"]
    if len(vocabulary) > 48:
        raise ValueError("configure at most 48 vocabulary pools")
    for key, values in vocabulary.items():
        if not key.isidentifier() or not isinstance(values, list) or not 1 <= len(values) <= 64 or any(
            not bounded_text(value, 64) for value in values
        ):
            raise ValueError(f"invalid vocabulary pool {key}")
    for name in ("programs", "stories", "slogans"):
        limit = 64 if name != "stories" else 24
        if not isinstance(data[name], list) or len(data[name]) > limit:
            raise ValueError(f"invalid {name} list")
    programs = {item["id"]: item for item in data["programs"]}
    stories = {item["id"]: item for item in data["stories"]}
    slogans = {item["text"]: item["weight"] for item in data["slogans"]}
    if len(programs) < 5 or sum(not item.get("rare", False) for item in programs.values()) < 5:
        raise ValueError("configure at least five regular programmes")
    for key in (*programs, *stories):
        if not SLUG.fullmatch(key):
            raise ValueError(f"invalid programme or story ID {key}")
    plates, _ = catalog()
    for item in programs.values():
        if (not bounded_text(item["title"], 64) or type(item["weight"]) is not int or not 1 <= item["weight"] <= 100
                or type(item.get("rare", False)) is not bool or item["art"] not in (*plates, "emblem")
                or not isinstance(item["briefs"], list) or not 1 <= len(item["briefs"]) <= 16):
            raise ValueError(f"invalid programme {item['id']}")
    for item in stories.values():
        if (not isinstance(item["programs"], list) or not isinstance(item["briefs"], list)
                or not 2 <= len(item["briefs"]) == len(item["programs"]) <= 6
                or any(key not in programs or programs[key].get("rare", False) for key in item["programs"])):
            raise ValueError(f"invalid story sequence {item['id']}")
    for item in (*programs.values(), *stories.values()):
        for brief in item["briefs"]:
            if not bounded_text(brief, 320):
                raise ValueError(f"invalid dispatch for {item['id']}")
            for _, field, spec, conversion in Formatter().parse(brief):
                if field is not None and (field not in vocabulary or spec or conversion):
                    raise ValueError(f"unknown or invalid dispatch pool {field}")
    if (IDENT not in slogans or len(slogans) < 3 or any(not bounded_text(text, 100) or type(weight) is not int
                                                      or not 1 <= weight <= 100 for text, weight in slogans.items())):
        raise ValueError("provide the 1000 YEARS signature and at least two other weighted slogans")
    return StationConfig(ascii_only, frequency, ident_min, ident_max, vocabulary, programs, stories, slogans)


def valid_broadcast(broadcast):
    if not isinstance(broadcast, dict):
        return False
    return (
        bounded_text(broadcast.get("title"), 64)
        and broadcast.get("kind") in SPECIAL
        and type(broadcast.get("minute")) is int and 0 <= broadcast["minute"] < 1440
        and type(broadcast.get("frequency")) is int and 100 <= broadcast["frequency"] <= 30000
        and type(broadcast.get("ascii")) is bool
        and isinstance(broadcast.get("art"), str)
        and (not broadcast["art"] or bool(SLUG.fullmatch(broadcast["art"])))
    )


def programme_heading(broadcast, ascii_only=False):
    hour, minute = divmod(broadcast["minute"], 60)
    separator = "--" if ascii_only else "—"
    return f"{hour:02d}:{minute:02d} {separator} {broadcast['title']}"


@dataclass(frozen=True)
class Dispatch:
    program: str
    subject: str
    brief: str
    art: str
    story: str = ""
    step: int = 0
    terms: dict | None = None


class Director:
    def __init__(self, config, session, retained=()):
        self.config = config
        self.session = session
        self.programs = deque(maxlen=3)
        self.subjects = deque(maxlen=14)
        self.readings = deque(maxlen=8)
        self.active_stories = {}
        self.story_done = {}
        self.last_story = -4
        self.last_rare = 0
        self.identity_due = 1
        self.last_signature = 0
        self.slogans = deque(maxlen=2)
        if retained:
            last = retained[-1]
            self.restore(last.get("world", {}).get("novograd"), last["turn"])
        for record in retained:
            scene = record.get("broadcast", {})
            if scene.get("kind") in ("programme", "ceremonial"):
                self.readings.append(record["text"])

    def restore(self, state, turn):
        self.identity_due = turn + 1
        if not isinstance(state, dict):
            return
        programs = state.get("programs", [])
        subjects = state.get("subjects", [])
        slogans = state.get("slogans", [])
        for values, queue_, limit in ((programs, self.programs, 3), (subjects, self.subjects, 14),
                                      (slogans, self.slogans, 2)):
            if isinstance(values, list):
                queue_.extend(value for value in values[-limit:] if bounded_text(value, 100))
        for key in ("identity_due", "last_signature", "last_story", "last_rare"):
            value = state.get(key)
            if type(value) is int and -4 <= value <= turn + 24:
                setattr(self, key, value)
        active = state.get("active_stories", {})
        if isinstance(active, dict):
            for key, story in list(active.items())[:2]:
                if key not in self.config.stories or not isinstance(story, dict):
                    continue
                step, due, terms = story.get("step"), story.get("due"), story.get("terms")
                if (type(step) is int and 1 <= step < len(self.config.stories[key]["briefs"])
                        and type(due) is int and 0 <= due <= turn + 24 and isinstance(terms, dict)):
                    self.active_stories[key] = {"step": step, "due": due, "terms": {
                        key: value for key, value in terms.items() if key in self.config.vocabulary
                        and bounded_text(value, 64)
                    }}
        done = state.get("story_done", {})
        if isinstance(done, dict):
            self.story_done = {key: value for key, value in done.items() if key in self.config.stories
                               and type(value) is int and 0 <= value <= turn}

    def snapshot(self):
        return {"novograd": {key: getattr(self, key) for key in ("identity_due", "last_signature", "last_story",
                                                                  "last_rare", "active_stories", "story_done")}
                | {"programs": list(self.programs), "subjects": list(self.subjects), "slogans": list(self.slogans)}}

    def random(self, number, attempt=0):
        return random.Random(f"{self.session}/novograd/{number}/{attempt}")

    def station_break(self, number, manual=False):
        if number < self.identity_due and not manual:
            return None
        rng = self.random(number)
        frequency = self.config.frequency
        signature = not self.last_signature or number - self.last_signature >= 22
        choice = 0 if signature or manual else rng.randrange(100)
        if choice < 72:
            pool = {text: weight for text, weight in self.config.slogans.items() if text not in self.slogans}
            slogan = IDENT if signature else rng.choices(list(pool), weights=list(pool.values()))[0]
            self.slogans.append(slogan)
            if slogan == IDENT:
                self.last_signature = number
            kind, title, art, text = "identity", "STATION IDENTIFICATION", "emblem", slogan
        elif choice < 82:
            groups = [" ".join(f"{rng.randrange(10000):04d}" for _ in range(4)) for _ in range(2)]
            kind, title, art, text = "numbers", "UNLISTED CARRIER", "antenna", "NVG-4    NVG-4\n" + "\n".join(groups)
        elif choice < 90:
            kind, title, art = "archival", "ARCHIVAL BROADCAST", "receiver"
            text = rng.choice((
                "Tape 3, 1976. The authority thanks residents for reporting the wind in the stairwells. Captured wind will be returned on presentation of its receipt.",
                "Tape 6, 1984. The panel district lift will stop at the eighth floor as soon as the building's seventh floor has finished drying.",
                "Tape 12, 1987. The night shift may collect the missing hour from the station clerk, who has kept it in his desk.",
            ))
        else:
            kind, title, art = "technical", "CARRIER INTERRUPTION", rng.choice(("vu", "testcard", "scope"))
            frequency += 9 if frequency < 29992 else -9
            text = rng.choice((
                "··· SIGNAL LOST ···\n\nDomestic Service confirms there has been no interruption.",
                "The 06:00 relay has been delayed until the clock resumes.\n\n[RELAY HELD BY AUTHORITY]",
                "Government bulletin begins after the tone. The gates at—\n\n[REMAINDER WITHHELD]",
            ))
        self.identity_due = number + rng.randint(self.config.ident_min, self.config.ident_max)
        return kind, title, art, frequency, text

    def dispatch(self, number, attempt=0, excluded=()):
        rng = self.random(number, attempt)
        if not attempt and number - self.last_story >= 3:
            if story := self.story_dispatch(number, rng):
                return story
        programs = [item for key, item in self.config.programs.items()
                    if key not in self.programs and key not in excluded and self.eligible(item, number)]
        if not programs:
            programs = [item for key, item in self.config.programs.items()
                        if key not in excluded and self.eligible(item, number)]
        item = rng.choices(programs, weights=[program["weight"] for program in programs])[0]
        key = item["id"]
        choices = [index for index in range(len(item["briefs"])) if f"{key}/{index}" not in self.subjects]
        index = rng.choice(choices or range(len(item["briefs"])))
        art = item["art"] if item.get("rare") or rng.random() < 0.28 else ""
        if art in ("factory", "monument") and rng.randrange(2):
            art = "chimneys" if art == "factory" else "flag"
        return Dispatch(key, f"{key}/{index}", item["briefs"][index].format_map(self.terms(rng)), art)

    def eligible(self, program, number):
        return not program.get("rare", False) or number >= 12 and number - self.last_rare >= 10

    def terms(self, rng):
        return {key: rng.choice(values) for key, values in self.config.vocabulary.items()}

    def story_dispatch(self, number, rng):
        candidates = []
        for key, active in self.active_stories.items():
            item = self.config.stories[key]
            if active["due"] <= number and item["programs"][active["step"]] not in self.programs:
                candidates.append((key, active["step"], self.terms(rng) | active["terms"]))
        if not candidates and len(self.active_stories) < 2 and number % 4 in (1, 3):
            for key, item in self.config.stories.items():
                if (key not in self.active_stories and number - self.story_done.get(key, -24) >= 24
                        and item["programs"][0] not in self.programs):
                    candidates.append((key, 0, self.terms(rng)))
        if not candidates:
            return None
        key, step, terms = rng.choice(candidates)
        item = self.config.stories[key]
        program = item["programs"][step]
        fields = {field for brief in item["briefs"] for _, field, _, _ in Formatter().parse(brief) if field}
        return Dispatch(program, f"story/{key}/{step}", item["briefs"][step].format_map(terms),
                        self.config.programs[program]["art"], key, step, {field: terms[field] for field in fields})

    def accept(self, dispatch, text, number):
        self.programs.append(dispatch.program)
        self.subjects.append(dispatch.subject)
        self.readings.append(text)
        if self.config.programs[dispatch.program].get("rare"):
            self.last_rare = number
        if dispatch.story:
            key = dispatch.story
            self.last_story = number
            step = dispatch.step + 1
            if step == len(self.config.stories[key]["briefs"]):
                self.active_stories.pop(key, None)
                self.story_done[key] = number
            else:
                self.active_stories[key] = {"step": step, "due": number + 4, "terms": dispatch.terms}

    def issue(self, text, brief, rot=True):
        words = normalize(text).split()
        if not 7 <= len(words) <= 58 or GENERIC.search(text) or IDENT in text or text.startswith(("#", "*")):
            return "empty or editorial broadcast"
        if not rot:
            return ""
        concrete = set(words) - STOP
        if len(concrete & (set(normalize(brief).split()) - STOP)) < 2:
            return "dispatch lost"
        if len(PAPERWORK.findall(text)) >= 3:
            return "paperwork loop"
        signature = shingles(words)
        opening = words[:5]
        openings = 0
        for previous in self.readings:
            old = normalize(previous).split()
            if overlap(signature, shingles(old)) >= 0.46:
                return "repeat bulletin"
            openings += old[:5] == opening
        if openings >= 2:
            return "repeat opening"
        return ""


def broadcast_minute(number):
    return (6 * 60 + (number - 1) * 5) % 1440


def read_dispatch(backend, view, theme, prompt, instructions, rejected):
    backend.start()
    messages = [{"role": "system", "content": theme.system_prompt}]
    if theme.system_example:
        brief, reading = theme.system_example
        messages.extend(({"role": "user", "content": brief}, {"role": "assistant", "content": reading}))
    messages.append({"role": "user", "content": prompt})
    inbox, stopped, worker = generation(backend, messages, "system", (theme.explorer, theme.system),
                                        rejected, False, instructions, finish_sentences=True)
    try:
        while True:
            view.pump(0.035)
            try:
                event, value = inbox.get_nowait()
            except queue.Empty:
                continue
            if event != "text":
                break
    finally:
        stopped.set()
    worker.join()
    return event, value


def novograd_live(theme, settings, backend, archive, view, session, turns, retained, deadline, config):
    director = Director(config, session, retained)
    last = retained[-1] if retained else None
    start = time.monotonic() - (last["elapsed"] if last else 0)
    number = last["turn"] if last else 0
    end = number + turns if turns else float("inf")
    instructions = instruction_spans(theme.system_prompt)
    failures = 0
    while number < end and time.monotonic() < deadline:
        number += 1
        began = time.monotonic()
        diagnostics = Counter()
        prompt, metrics = "", {}
        minute = broadcast_minute(number)
        station_break = director.station_break(number, manual=view.take_fracture())
        if station_break:
            kind, title, art, frequency, text = station_break
            idle = 0
        else:
            frequency = config.frequency
            excluded = []
            text = None
            for attempt in range(2):
                dispatch = director.dispatch(number, attempt, excluded)
                program = config.programs[dispatch.program]
                title, art = program["title"], dispatch.art
                kind = "ceremonial" if art == "emblem" else "programme"
                prompt = f"Programme: {title}.\nDispatch: {dispatch.brief}."
                event, value = read_dispatch(backend, view, theme, prompt, instructions, attempt)
                if event == "missing":
                    raise ModelMissing(value)
                if event == "error":
                    diagnostics["backend unavailable"] += 1
                    failures += 1
                    if backend.private and failures % 3 == 0:
                        backend.close()
                    break
                failures = 0
                issue = value if event == "rejected" else director.issue(value, dispatch.brief, settings.rot_enabled)
                if not issue:
                    text, metrics = value, backend.stats
                    if event == "trimmed":
                        diagnostics["trimmed cutoff"] += 1
                    break
                excluded.append(dispatch.program)
                diagnostics[issue] += 1
                if time.monotonic() >= deadline:
                    return
            if text is None:
                text = dispatch.brief[0].upper() + dispatch.brief[1:].rstrip(".!?") + "."
                diagnostics["scheduled wire copy"] += 1
            director.accept(dispatch, text, number)
            idle = (time.monotonic() - began) * (1 / settings.duty_cycle - 1)
            if failures:
                idle = max(idle, min(30, 2 ** min(5, failures - 1)))

        broadcast = {"kind": kind, "title": title, "minute": minute, "frequency": frequency,
                     "art": art if settings.procedural else "", "ascii": config.ascii}
        aired = round(time.monotonic() - start, 3)
        record = {
            "version": 1, "id": session, "turn": number, "theme": theme.snapshot(), "model": settings.model,
            "role": "system", "format": theme.presentation, "text": text, "input": prompt, "cue": "",
            "started": aired, "elapsed": aired,
            "broadcast": broadcast, "world": director.snapshot(), "metrics": metrics, "diagnostics": dict(diagnostics),
            "presentation": {"observe": settings.mode == "observe", "typing_ms": settings.typing_ms,
                             "glitch_chance": 0.0},
        }
        view.begin("system", theme.system, "", record)
        view.target(text)
        view.drain()
        record["elapsed"] = round(time.monotonic() - start, 3)
        archive.append(record)
        view.commit(record)
        if number < end:
            delay = settings.pause * (1.8 if kind in ("identity", "ceremonial", "technical", "numbers") else 1)
            view.wait(max(0, min(max(delay, idle), deadline - time.monotonic())))
