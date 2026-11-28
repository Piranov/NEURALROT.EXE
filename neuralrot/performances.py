"""Finite samplers for the performances that have no dialogue loop."""
import queue
import random
import re
import textwrap
import time
import unicodedata

from .engine import generation
from .text import clean, inline

MORSE = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", """
.- -... -.-. -.. . ..-. --. .... .. .--- -.- .-.. -- -. --- .--. --.- .-. ... - ..- ...- .-- -..- -.-- --..
----- .---- ..--- ...-- ....- ..... -.... --... ---.. ----.
""".split()))
MORSE.update({".": ".-.-.-", ",": "--..--", "?": "..--..", "/": "-..-.", "=": "-...-",
              ":": "---...", "-": "-....-", "+": ".-.-.", "@": ".--.-.", "'": ".----.",
              "(": "-.--.", ")": "-.--.-", '"': ".-..-."})


def encode_morse(plaintext):
    source = unicodedata.normalize("NFKD", plaintext.upper())
    source = "".join(char for char in source if not unicodedata.combining(char))
    words = [" ".join(MORSE[char] for char in word if char in MORSE) for word in source.split()]
    return "   ".join(filter(None, words))


def morse_marks(encoded):
    """Yield each mark with its on-time and following silence in dit units."""
    marks = list(re.finditer(r"[.-]", encoded))
    for index, match in enumerate(marks):
        mark = match.group()
        next_at = marks[index + 1].start() if index + 1 < len(marks) else None
        gap = encoded[match.end():next_at] if next_at is not None else ""
        silence = (7 if len(gap) >= 3 else 3 if gap else 1) if next_at is not None else 0
        yield match.end(), 3 if mark == "-" else 1, silence


def radio_frame(rng, number):
    station = rng.choice(("N0NULL", "DE V7M", "CQ CQ DE K0DUSK", "F8MIR", "DE U4ASH"))
    if number % 7 in (0, 1):
        return "CQ CQ DE N0NULL", 3, 3.0
    if number % 5 == 0:
        groups = " ".join("".join(rng.choices("0123456789", k=3)) for _ in range(3))
        return f"{station} {groups}", 1, 6.0
    message = rng.choice(("THE ROOM IS STILL LIT", "WAIT UNTIL THE SECOND DAWN", "TEST KEY AT DUSK",
                          "RETURN THE EMPTY TAPE", "ONE LANTERN ON THE HILL", "NO REPLY FROM TOWER 3"))
    return f"{station} {message}", rng.randint(1, 3), rng.choice((0.55, 1.4, 2.2, 5.8))


CATS = (
    (" /\\_/\\", "( o.o )", " > ^ <"),
    ("   /) /)", "  ( -.-)", " (___)ﾉ"),
    (" /ᐠ . ᴗ.ᐟ\\", "(_(__)__)"),
    ("       /\\_/\\     /\\_/\\", "  _   ( =^.^=)   ( o.o )", " (_＼  /)  (\\    > ^ <"),
)
SOUNDS = ("mrrrp", "ぷるるる", "にゃあ", "мяу", "miau", "kurnau", "야옹", "مواء", "purr", "hssss",
          "prrrt", "meep", "ฅ(＾・ω・＾ฅ)", "😺", "🐈", "🐾", "😾")


def cat_frame(rng, intensity, number):
    if number % (7 - intensity) == 0:
        picture = rng.choice(CATS)
        copies = 1 + intensity // 2
        rows = ["   ".join([row.ljust(24)] * copies).rstrip() for row in picture]
        return "\n".join(rows * (1 + (intensity == 5) * 4))
    long = "m" + "e" * rng.randint(2, 12 * intensity) + "E" * rng.randint(0, 6 * intensity)
    long += "o" * rng.randint(1, 13 * intensity) + "W" * rng.randint(2, 8 * intensity)
    chunks = [rng.choice((*SOUNDS, long)) for _ in range(intensity + 1)]
    return "  ".join(chunks)[:600]


def coherent_equation(rng, number, width):
    a, b = rng.randint(2, 9), rng.randint(2, 8)
    choices = (
        (f"∫₀^{a} ({b}x + {a}) dx", f"= [{b}x²/2 + {a}x]₀^{a}", f"= {b*a*a}/2 + {a*a}", f"= {b*a*a+2*a*a}/2"),
        (f"det ⎡ {a}  {b} ⎤", f"    ⎣ {b}  {a} ⎦", f"= {a}² − {b}² = {a*a-b*b}"),
        (f"∑ₙ₌₁^∞ 1/{a}ⁿ  =  1/({a} − 1)", f"∏ₖ₌₁^{b} (k + 1)/k  =  {b+1}"),
        ("y′′ + y = 0", "y(x) = A cos(x) + B sin(x)", "y(0) = A    y′(0) = B"),
        ("∫₋∞^∞ exp(−πx²) exp(−2πiξx) dx", "= exp(−πξ²)"),
        ("φ = 1 + 1/(1 + 1/(1 + …))", "φ² − φ − 1 = 0", "φ = (1 + √5)/2"),
        ("Aᵢⱼ = Aⱼᵢ    Bᵢⱼ = −Bⱼᵢ", "∑ᵢⱼ Aᵢⱼ Bᵢⱼ = 0"),
        ("i² = −1", "exp(iπ) + 1 = 0", "limₙ→∞ (1 + z/n)ⁿ = exp(z)"),
    )
    rows = (line if len(line) <= width else textwrap.fill(line, width, subsequent_indent="    ",
                                                        break_long_words=False)
            for line in choices[number % len(choices)])
    return "\n".join(rows)


def equation_tree(rng, depth, budget):
    leaf = rng.choice(("x", "ψ", "ζ", "λ²", "∇φ", "iπ", "Tᵢⱼ", "δ⁻¹", "∞", "0⁻"))
    if depth <= 0 or budget < 16:
        return leaf if len(leaf) <= budget else "x"
    operator = rng.choice(("∫₀^∞", "∑ₖ₌₁^∞", "∏ₙ∈ℤ", "∂/∂τ", "limₓ→∞", "ℱ"))
    left = equation_tree(rng, depth - 1, (budget - len(operator) - 7) // 2)
    right = equation_tree(rng, depth - 1, budget - len(operator) - len(left) - 7)
    return f"{operator}({left} ⊛ {right})"


def equation_frame(rng, number, mode, depth, width):
    if mode == "coherent" or (mode == "mixed" and number % 3 == 0):
        return coherent_equation(rng, number, width)
    if number % 7 == 0:
        height = min(10, depth + 3)
        columns = min(10, (width - 4) // 5)
        return "\n".join(("⎡ " if row == 0 else "⎣ " if row == height - 1 else "⎢ ")
                         + "  ".join(rng.choice((" 0", " i", "−λ", " ∞", " ψ")) for _ in range(columns))
                         + (" ⎤" if row == 0 else " ⎦" if row == height - 1 else " ⎥")
                         for row in range(height))
    lines = [equation_tree(rng, depth, width)]
    lines.extend(" " * i + "≜ " + equation_tree(rng, depth, width - i - 2) for i in range(1, depth + 1))
    return "\n".join(lines)


def local_record(theme, session, number, text, started, elapsed, *, plaintext="", phase=None, model="procedural"):
    return {"version": 1, "id": session, "turn": number, "theme": theme.snapshot(), "model": model,
            "role": "system", "text": text, "input": plaintext, "cue": "",
            "format": theme.presentation, "started": round(started, 3), "elapsed": round(elapsed, 3),
            "phase": phase or {}}


def assisted_text(theme, backend, view):
    if not backend:
        return ""
    try:
        backend.start()
    except OSError:
        return ""
    messages = [{"role": "system", "content": theme.system_prompt},
                {"role": "user", "content": theme.seed}]
    inbox, stopped, worker = generation(backend, messages, "explorer", (theme.explorer, theme.system), 0, False, set())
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
    return clean(value) if event == "done" else ""


def procedural_live(theme, settings, backend, archive, view, session, turns, previous, deadline):
    number = previous["turn"] if previous else 0
    offset = previous["elapsed"] if previous else 0
    start = time.monotonic() - offset
    remaining = turns
    while (not turns or remaining) and time.monotonic() < deadline:
        began = time.monotonic() - start
        number += 1
        rng = random.Random(f"{session}/{number}")
        voice = assisted_text(theme, backend, view) if backend and number % 4 == 1 else ""
        plaintext, phase = "", {}
        if theme.performance == "cats":
            text = cat_frame(rng, settings.cat_intensity, number)
            sound = inline(voice)[:100]
            if re.fullmatch(r"[mMpPrRhHsSeEoOwWaAuUiI!?. ]{2,100}", sound):
                text = f"{text}\n{sound}"
            delay = (6 - settings.cat_intensity) * settings.pause
            phase = {"color": rng.randrange(3)}
        elif theme.performance == "morse":
            plaintext, strength, gap = radio_frame(rng, number)
            if any(char in MORSE for char in voice.upper()):
                plaintext = inline(voice)[:25 if settings.morse_timing else 48]
            encoded = encode_morse(plaintext)
            if not encoded:
                encoded = encode_morse("CQ DE N0NULL")
            if number % 13 == 0 and len(encoded) > 5:
                cut = rng.randrange(2, len(encoded) - 2)
                encoded = encoded[:cut] + " " + encoded[cut + 1:]
            text = encoded
            phase = {"strength": strength, "wpm": settings.morse_wpm if settings.morse_timing else 0}
            delay = gap * settings.pause * 24 / settings.morse_wpm
        else:
            text = equation_frame(rng, number, settings.equation_mode, settings.equation_depth, settings.equation_width)
            delay = settings.pause
        record = local_record(theme, session, number, text, began, time.monotonic() - start,
                              plaintext=plaintext, phase=phase, model=settings.model if voice else "procedural")
        record["presentation"] = {"observe": settings.mode == "observe", "typing_ms": settings.typing_ms,
                                  "glitch_chance": settings.glitch_chance}
        view.begin("system", theme.system, "", record)
        if theme.performance == "morse" and settings.morse_timing and view.interactive:
            reveal_morse(view, text, settings.morse_wpm)
        else:
            view.target(text)
            view.drain()
        record["elapsed"] = round(time.monotonic() - start, 3)
        archive.append(record)
        view.commit(record)
        if turns:
            remaining -= 1
        if not turns or remaining:
            view.wait(max(0, min(delay, deadline - time.monotonic())))


def reveal_morse(view, text, wpm, speed=1):
    unit = 1.2 / (wpm * speed)
    tick = time.monotonic()
    for end, on, silence in morse_marks(text):
        view.target(text[:end])
        view.pump(0)
        tick += (on + silence) * unit
        view.wait(max(0, tick - time.monotonic()))
