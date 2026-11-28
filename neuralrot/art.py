"""Small deterministic plates shared by the renderer and fictional sensors."""
import math
import random

WIDTH = 33
HEIGHT = 7


def grid(rule, width=WIDTH, height=HEIGHT):
    return ["".join(rule(x, y) for x in range(width)).rstrip() for y in range(height)]


def geometry(rng):
    step = rng.choice((3, 4, 5))
    return grid(lambda x, y: "*" if (abs(x - 16) + 2 * abs(y - 3)) % step == 0 else " ")


def scope(rng):
    phase = rng.randrange(9)
    return grid(lambda x, y: "●" if y == 3 + round(2 * math.sin((x + phase) / 3)) else
                "─" if y == 3 else " ")


def waterfall(rng):
    return grid(lambda x, y: " .░▒▓"[min(4, (x + y * 2) % 9 // 2 + rng.randrange(2))])


def glyphs(rng):
    return grid(lambda x, y: rng.choice("  ·╬┘╡§○▒░") if (x + y) % 3 else " ")


def creature(rng):
    eyes = rng.choice(("o o", "@ @", "° °", "◊ ◊"))
    legs = rng.choice(("_/| |\\_", " ~/   \\~", "  l_|_l"))
    return [r"    .-------.       .", r"   /  " + eyes + r"  \    _/ ",
            r"  <     w     >--[===]", r"   \_________/      '", "      " + legs]


def hexblock(rng):
    start = rng.randrange(4096)
    return [f"{start + y*8:04X}  " + " ".join(f"{rng.randrange(256):02X}" for _ in range(8))
            for y in range(5)]


def circuit(rng):
    a, b = rng.sample(("R7", "S0", "U3", "Y8"), 2)
    return [f"    {a}             {b}", "  +--[ ]--+------+--[ ]--+",
            "  |       |      |       |", "  o       +--/ --+       o", " IN          ?           OUT"]


def floorplan(rng):
    room = rng.randrange(2, 90)
    return ["  +------+   +-------------+", f"  | {room:02d}   |...|    POOL     |",
            "  +--/---+   +------/------+", "     :..............:", "     :               ?"]


def mandala(rng):
    centre = rng.choice(("o", "*", "+"))
    return grid(lambda x, y: " .:+*"[int(math.hypot(x - 16, (y - 3) * 2.6)) % 5]
                if (x, y) != (16, 3) else centre)


def barcode(rng):
    stripes = "".join(rng.choice(" │▌█") for _ in range(WIDTH))
    return [stripes if y != 2 else stripes[:13] + " ? " + stripes[16:] for y in range(4)] + [
        f"        {rng.randrange(10000):04d}   {rng.randrange(10000):04d}  ⌁"]


def mathplate(rng):
    noun = rng.choice(("soup", "dust", "Thursday", "∅"))
    return ["           1", f"  ∞ =  ───────── × {noun}", "        (  -0  )", "          ||", "          /\\    (units missing)"]


def demoscene(rng):
    angle = rng.uniform(0, 6)
    return grid(lambda x, y: " .:╱▓"[int((math.sin(x / 3 + angle + y) + 1) * 2)
                                     if abs(x - 16) < y * 3 + 4 else 0])


GENERATORS = {
    "geometry": geometry, "scope": scope, "waterfall": waterfall, "glyphs": glyphs, "creature": creature,
    "hex": hexblock, "circuit": circuit, "map": floorplan, "mandala": mandala, "barcode": barcode,
    "math": mathplate, "demoscene": demoscene,
}


def valid_spec(spec):
    return (isinstance(spec, dict) and isinstance(spec.get("kind"), str) and spec["kind"] in GENERATORS
            and type(spec.get("seed")) is int and 0 <= spec["seed"] < 2**32
            and type(spec.get("feed")) is bool)


def plate(spec):
    if not valid_spec(spec):
        return ()
    return tuple(GENERATORS[spec["kind"]](random.Random(spec["seed"])))
