"""Hand-set plates and bounded terminal diagrams for the fictional mirror."""
from functools import lru_cache

from .settings import ROOT, read_toml

INK = {"red": (167, 1), "yellow": (185, 3), "cream": (230, 7), "amber": (179, 3), "green": (107, 2)}
DYNAMIC = ("board", "network", "calculation", "timeline", "map", "interference", "hex", "barcode", "numbers")


@lru_cache(maxsize=1)
def plates():
    return read_toml(ROOT / "themes" / "paranoia" / "art.toml")["art"]


def label(text, limit):
    text = text.upper().encode("ascii", "replace").decode("ascii")
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "."


def lines(*text, ink="cream"):
    return [[(row, ink)] for row in text]


def evidence_board(scene, width):
    obj, linked, org, exhibit = scene["nodes"]
    stamp = f"{scene['year']} / {scene['number']:03d}"
    if width < 44:
        nodes = [label(value, max(2, width - 8)) for value in (obj, linked, org, stamp)]
        return [[("  [" + nodes[0] + "]", "cream")], [("   |", "red")],
                [("  [" + nodes[1] + "]", "yellow")], [("   |", "red")],
                [("  [" + nodes[2] + "]", "amber")], [("   +-- ", "red"), (nodes[3], "green")]]
    cell = min(25, (width - 6) // 2)
    indent = max(0, cell - 10)
    node = lambda value: "[" + label(value, cell - 2).ljust(cell - 2) + "]"
    return [
        [(node(obj), "cream"), ("-----", "red"), (node(linked), "yellow")],
        [(" " * (cell // 2) + "|" + " " * (cell + 4) + "|", "red")],
        [(node(exhibit), "cream"), ("--+--", "red"), (node(stamp), "green")],
        [(" " * (cell + 2) + "|", "red")],
        [(" " * indent + "[" + label(org, min(width - indent - 2, 40)) + "]", "amber")],
    ]


def artwork(kind, scene, width, blink=0):
    if not kind or width < 12:
        return []
    if kind in ("board", "network"):
        return evidence_board(scene, width)
    number, year = scene["number"], scene["year"]
    if kind == "calculation":
        obj = label(scene["nodes"][0], max(2, width - 9))
        factor = 2 + number % 7
        return lines(f" {obj}: {number:4d}", f" EXHIBIT YEAR: {year:4d}", "",
                     f" {number} x {factor} = {number * factor}", f" {year} - {number * factor} = {year - number * factor}", ink="yellow")
    if kind == "timeline":
        return [[(f" {year:04d}", "yellow"), (" ----[ FILED ]", "red")],
                [("          |", "red")], [(" [ DENIED ]----", "red"), (f"{year:04d}", "yellow")],
                [("          +----[ WHICH COPY? ]", "red")]]
    if kind == "map":
        return lines(f"  N   [{label(scene['place'], max(2, width - 9))}]", "  ^          x", "  +---+------+---+", "  |          | x |",
                     "  [ MIRROR ] +---+", ink="amber")
    if kind == "numbers":
        return lines(" .-- MIR-7 / UNLISTED --.", f" |     {number:04d}  {year:04d}     |", " '---------------------'", ink="green")
    if kind == "hex":
        raw = f"{number:04d}{year:04d}MIRROR07".encode("ascii")
        return lines(*(f" {index:04X} : " + " ".join(f"{value:02X}" for value in raw[index:index + 4])
                       for index in range(0, len(raw), 4)), ink="green")
    if kind == "barcode":
        pattern = "".join("|| " if bit == "1" else "|  " for bit in f"{number:08b}"[-8:])
        return lines(pattern, pattern, f"  07 {number:04d} {year:04d}", ink="amber")
    if kind == "interference":
        stripe = ("#=:." if blink % 3 else ".:=#") * min(width // 4, 12)
        return lines(stripe, "---- CARRIER MIRRORED ----", stripe, ink="green")
    plate = plates().get(kind)
    if plate:
        return lines(*plate["rows"].splitlines(), ink=plate["ink"])
    return []
