"""Independent model-made text art with a short-lived source of visual fragments."""
import random
import re
import time
from collections import Counter, deque
from difflib import SequenceMatcher

from .backend import BackendError, ModelMissing
from .engine import read_segment
from .rot import STOP, normalize
from .settings import WINDOWS
from .text import clean

FORM_SHAPES = (
    "Make it tall and narrow.",
    "Make it wide and only a few lines high.",
    "Let the lettering itself make the shape.",
    "Use a dense arrangement of letters and marks.",
    "Mix alphabets or invent a few glyphs.",
)
SHAPES = (*FORM_SHAPES, "Use large gaps and very few marks.", "Use an uneven silhouette with an open edge.")
SEED_GLYPHS = (r"/\_.:+-=|'~", "╱╲░▒╳·°", "[](){}<>#%@")
FRAGMENT = re.compile(r"\S+(?: +\S+){0,2}")
LETTERS = re.compile(r"[^\W_]+(?: +[^\W_]+)*")
STROKES = re.compile(r"([^\w\s])\1+")
CODE_LINE = re.compile(
    r"^(?:"
    r"(?:print|printf|puts|console\.log|System\.out\.print(?:ln)?|std::print(?:ln)?)\s*\(.+"
    r"|from [\w.]+ import (?:[\w*]|\()|import (?:[\w.]+(?:\s*(?:,| as | from |;)|$)|['\"])"
    r"|(?:async )?def \w+\(.*\)(?: *-> *[^:]+)?:|(?:async )?function \w*\s*\(.*\)\s*\{"
    r"|#\s*include\s*[<\"]|(?:int|void|func) \w+\s*\(.*\)\s*\{"
    r"|(?:return|yield) (?:[\w.]+\(|['\"])|(?:for|while) .+(?: in .+:|\)\s*\{)"
    r"|</?(?:svg|canvas|html|script|figure)\b[^>]*>"
    r"|<(?:text|line|rect|path|circle|polygon|img)\s+\w+=['\"]"
    r")"
)
CODE_ASSIGN = re.compile(
    r"^(?:(?:const|let|var|char\s*\*)\s+)?[A-Za-z_]\w*\s*(?:\+?=|:=)\s*"
    r"(?:[bfruBRFU]{0,2}['\"`]|\[\s*(?:['\"]|$)|[\w.]+\s*\(|\w+\s*\+\s*['\"])"
)
CODE_SUPPORT = re.compile(
    r"^(?:['\"][^\n]*['\"]\s*(?:[+,;]|[)\]]+;?)?|[{}\[\]();]+|//.*|/\*.*|\*/"
    r"|using namespace [\w:]+;|(?:const )?(?:int|float|double|char|bool) \w+(?:\[[^\]]+\])?(?:\s*=\s*[^;]+)?;)$"
)
CODE_CONCAT = re.compile(r"""['"]\s*\+\s*['"]|=\s*\w+\s*\+\s*['"]""")
TRIPLE_QUOTE = re.compile(r"""'{3}|"{3}""")
CAT_EARS = re.compile(r"(?:[/╱][/\\╲]?[ _.-]{0,8}[/╱][\\╲]|[∧^][ _.-]{1,8}[∧^])")
CAT_EYES = re.compile(r"[({|/╱]\s*[oO0@*xX.°•●◉^=ø]\s*[._wωv^△ᴗ'O-]?\s*[oO0@*xX.°•●◉^=ø]\s*[)}|\\╲]")
CAT_INLINE = re.compile(r"=\s*\^\s*[oO0.°•_wωv-]{1,3}\s*\^\s*=")
CAT_COOLDOWN = 4
SOURCE_RETRY_LIMIT = 6
ART_RETRY_LIMIT = 12


def source_lines(text):
    """Count rows that make up recognizable source, including a string literal's body."""
    strong = assignments = support = 0
    quote = ""
    for row in text.splitlines():
        row = row.strip()
        if quote:
            strong += bool(row)
            if quote in row:
                quote = ""
        elif (statement := CODE_LINE.match(row)) or (assignment := CODE_ASSIGN.match(row)):
            quotes = TRIPLE_QUOTE.findall(row)
            if len(quotes) % 2:
                quote = quotes[-1]
            if statement or quote or (assignment and CODE_CONCAT.search(row)):
                strong += 1
            else:
                assignments += 1
        elif (strong or assignments) and CODE_SUPPORT.match(row):
            support += 1
    if not strong and assignments < 2:
        return 0
    return strong + assignments + support


def cat_motif(text):
    rows = [line for line in text.splitlines() if line.strip()]
    return any(CAT_EARS.search(row) and any(CAT_EYES.search(face) for face in rows[i + 1:i + 3])
               for i, row in enumerate(rows)) or bool(CAT_INLINE.search(text))


def fragment(text, rng):
    return rng.choice(FRAGMENT.findall(text))[:48]


def opening(text):
    rows = []
    for line in text.split("\n")[:12]:
        if sum(map(len, rows)) + len(line) + len(rows) > 400:
            break
        rows.append(line)
    return "\n".join(rows) if any(row.strip() for row in rows) else text[:120]


def request(theme, recent, rng, *, raw=False, fresh=False, chain=0, steer=False):
    mode = "spontaneous"
    seeds = []
    if recent and not fresh and chain < 2:
        pick = rng.random()
        if pick < 0.14:
            mode, seeds = "mutation", [fragment(recent[-1], rng)]
        elif pick < 0.22:
            mode, seeds = "continuation", [opening(recent[-1])]
        elif pick < 0.29 and len(recent) >= 3:
            others = [value for value in list(recent)[:-2] if value != recent[-1]]
            if others:
                mode, seeds = "collision", [fragment(rng.choice(others), rng), fragment(recent[-1], rng)]
    if raw:
        if not seeds and (fresh or rng.random() < 0.8):
            glyphs = SEED_GLYPHS[1] if steer else rng.choice(SEED_GLYPHS)
            seeds = [" " * rng.randrange(5) + "".join(rng.choices(glyphs, k=rng.randint(3, 8)))]
        return mode, "ASCII art\n\n" + "\n".join(seeds)

    prompt = theme.system_prompt
    if mode == "mutation":
        prompt += f" Transform this scrap into something different:\n{seeds[0]}"
    elif mode == "continuation":
        prompt += f" Develop the shape of this scrap in a new piece:\n{seeds[0]}"
    elif mode == "collision":
        prompt += " Cross these disconnected scraps:\n" + "\n".join(seeds)
    elif fresh or rng.random() < 0.55:
        prompt += " " + rng.choice(FORM_SHAPES if steer else SHAPES)
    return mode, prompt


def repetition(recent, sensitivity):
    if len(recent) < 4:
        return ""
    threshold = max(3, len(recent) - 1 - int(sensitivity > 0.8))
    captions = [normalize(text) for text in recent]
    if recent.count(recent[-1]) >= threshold or (
        captions[-1] and captions.count(captions[-1]) >= threshold
    ):
        return "repeated artifact or caption"
    words = Counter(word for caption in captions
                    for word in set(caption.split()) - STOP if len(word) >= 4 and not word.isdigit())
    if words and words.most_common(1)[0][1] >= threshold:
        return "recurring vocabulary"

    forms = ["\n".join(STROKES.sub(r"\1", LETTERS.sub("w", row.strip()))
                       for row in text.splitlines() if row.strip())[:320] for text in recent]
    openings = ["\n".join(form.split("\n")[:3]) for form in forms]
    opening_form = openings[-1]
    if opening_form.count("\n") == 2 and len(opening_form.replace("w", "")) >= 8:
        if openings.count(opening_form) >= max(3, len(recent) // 2 + int(sensitivity < 0.35)):
            return "repeated visual structure"
    latest = forms[-1]
    if "\n" in latest and len(latest.replace("w", "").strip()) >= 5:
        similar = sum(SequenceMatcher(None, latest, older, autojunk=False).ratio() >= 0.86
                      for older in forms)
        if similar >= threshold:
            return "repeated visual structure"
    return ""


def artpack_live(theme, settings, backend, archive, view, session, turns, retained, deadline):
    turn = retained[-1]["turn"] if retained else 0
    start = time.monotonic() - (retained[-1]["elapsed"] if retained else 0)
    end = turn + turns if turns else float("inf")
    recent = deque(maxlen=settings.rot_window)
    cats = deque(maxlen=4)
    cooldown = 0
    retry_cat = False
    chain = 0
    for record in retained:
        if record["theme"].get("performance") != "artpack":
            continue
        if record.get("reset_history"):
            recent.clear()
        text = clean(record["text"])
        if text.strip():
            recent.append(text)
            cats.append(cat_motif(text))
        counts = record.get("diagnostics") or {}
        remaining = counts.get("cat motif cooldown remaining")
        cooldown = remaining - 1 if type(remaining) is int and 1 < remaining <= CAT_COOLDOWN else 0
        mode = counts.get("generation mode")
        chain = chain + 1 if mode in ("mutation", "continuation", "collision") else 0
    rng = random.Random()
    diagnostics = Counter()
    failures = rejected = 0
    raw = settings.format == "completion"
    reset = ""
    snapshot = theme.snapshot()

    while turn < end and time.monotonic() < deadline:
        if view.take_fracture():
            reset = "manual reset"
        if settings.rot_enabled and not cooldown and cats and cats[-1] and sum(cats) >= 2:
            cooldown, retry_cat = CAT_COOLDOWN, True
            cats.clear()
            reset = "repeated cat motif"
        elif recent and settings.rot_enabled and not reset:
            reset = repetition(recent, settings.rot_sensitivity)
        if reset:
            recent.clear()
        steer = bool(cooldown or diagnostics["source code"])
        mode, prompt = request(theme, recent, rng, raw=raw, fresh=bool(reset or rejected or cooldown),
                               chain=chain, steer=steer)
        messages = [{"role": "user", "content": prompt if not raw else theme.system_prompt}]
        began = time.monotonic()
        event, value = read_segment(backend, view, messages, (), rejected,
                                    finish_sentences=False, artwork=True, raw_prompt=prompt if raw else None)
        ended = time.monotonic()
        idle = (ended - began) * (1 / settings.duty_cycle - 1)
        if event == "missing":
            launcher = "NEURALROT.EXE" if WINDOWS else "neuralrot"
            remedy = (f"run {launcher} --pull --model {settings.model}" if not settings.endpoint or WINDOWS
                      else "install the model on the configured loopback backend")
            raise ModelMissing(f"{value}; {remedy}")
        cat = False
        if event in ("done", "trimmed"):
            if source_lines(value) * 2 > sum(bool(line.strip()) for line in value.splitlines()):
                event, value = "rejected", "source code"
            else:
                cat = cat_motif(value)
                if cat and cooldown and retry_cat:
                    retry_cat = False
                    event, value = "rejected", "cat motif cooldown"
        if event in ("rejected", "error"):
            if event == "error":
                failures += 1
                if backend.private and failures % 3 == 0:
                    backend.close()
                delay = min(30, 2 ** min(failures - 1, 5))
                diagnostics["carrier-lost"] += 1
            else:
                failures = 0
                rejected += 1
                delay = min(12, 0.4 * rejected)
                diagnostics[value] += 1
                if diagnostics["source code"] >= SOURCE_RETRY_LIMIT:
                    raise BackendError(f"{settings.model} repeatedly returned source code. Try another model or prompt format.")
                if rejected >= ART_RETRY_LIMIT:
                    raise BackendError(f"{settings.model} did not finish an artwork after {rejected} attempts ({value}).")
            view.cancel("ARTWORK RETRY", value)
            view.wait(max(0, min(max(idle, delay), deadline - ended)))
            continue

        if event == "trimmed":
            diagnostics["trimmed cutoff"] += 1
        turn += 1
        record = {
            "version": 1, "id": session, "turn": turn,
            "theme": snapshot, "model": settings.model, "role": "system",
            "input": prompt, "text": value, "cue": "", "format": theme.presentation,
            "started": round(began - start, 3), "elapsed": round(ended - start, 3),
            "reset_history": bool(reset),
            "diagnostics": dict(diagnostics) | {"generation mode": mode, "raw completion": raw},
            "metrics": backend.stats,
            "presentation": {"observe": settings.mode == "observe", "typing_ms": settings.typing_ms,
                             "glitch_chance": 0},
        }
        if reset:
            record["diagnostics"]["context reset"] = reset
        if cooldown:
            record["diagnostics"]["cat motif cooldown remaining"] = cooldown
        archive.append(record)
        view.begin("system", theme.system, "", record)
        view.target(value)
        view.drain()
        view.commit(record)
        recent.append(value)
        cats.append(cat)
        cooldown = max(0, cooldown - 1)
        chain = chain + 1 if mode != "spontaneous" else 0
        reset = ""
        failures = rejected = 0
        diagnostics.clear()
        if turn < end:
            view.wait(max(0, min(ended + max(settings.pause, idle), deadline) - time.monotonic()))
