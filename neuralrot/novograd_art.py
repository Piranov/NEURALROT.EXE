"""Editable terminal plates for Radio Novograd."""
from functools import lru_cache
from itertools import groupby
from math import sin
from unicodedata import normalize

from .settings import ROOT, read_toml

# ANSI foregrounds with 8-color approximations.
INK = {
    "red": (167, 1), "cream": (223, 7), "gold": (179, 3),
    "amber": (137, 3), "olive": (143, 2), "steel": (109, 6),
}

PUNCTUATION = str.maketrans({"★": "*", "—": "-", "·": ".", "’": "'", "‘": "'", "“": '"', "”": '"'})


def ascii_text(value):
    return normalize("NFKD", value.translate(PUNCTUATION)).encode("ascii", "ignore").decode("ascii")


@lru_cache(maxsize=1)
def catalog():
    source = read_toml(ROOT / "themes" / "novograd" / "art.toml")
    return source["art"], str.maketrans(source["ascii"])


def animation(effect, phase, ascii_only):
    if effect == "vu":
        level = 14 + round(7 * sin(phase * 0.65) + 3 * sin(phase * 1.7))
        return [("  | ", "amber"), (("#" if ascii_only else "█") * level, "olive"),
                (("." if ascii_only else "░") * (22 - level) + " |", "amber")]
    if effect == "scope":
        glyphs = "_.-^" if ascii_only else "▁▂▅▇"
        wave = "".join(glyphs[round(1.5 + 1.5 * sin(x / 2 - phase * 0.52))] for x in range(25))
        return [("  | " + wave + " |", "olive")]
    bar = "#" if ascii_only else "█"
    bands = tuple(INK)
    tick = phase // 2 % len(bands)
    return [("  ", "cream")] + [(bar * 4, bands[(index + tick) % len(bands)]) for index in range(len(bands))]


def artwork(kind, width, height, phase, *, ascii_only=False, ceremonial=False):
    plates, translation = catalog()
    if kind == "emblem":
        if ceremonial and width >= 43 and height >= 16:
            kind = "emblem-large"
        elif width >= 32 and height >= 9:
            kind = "emblem-medium"
        else:
            kind = "emblem-compact"
    plate = plates.get(kind)
    if plate is None:
        return []
    rows = plate["rows"].splitlines()
    if len(rows) > height:
        return []
    default = plate["color"]
    overrides = plate.get("ink", {})
    result = []
    for index, row in enumerate(rows):
        if index == 1 and plate.get("animate"):
            result.append(animation(plate["animate"], phase, ascii_only))
            continue
        parts = []
        for color, run in groupby(row, key=lambda char: overrides.get(char, default)):
            text = "".join(run)
            if ascii_only:
                text = text.translate(translation).encode("ascii", "replace").decode("ascii")
            parts.append((text, color))
        result.append(parts)
    return result
