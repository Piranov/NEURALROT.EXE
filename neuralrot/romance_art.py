"""Small fixed compositions for the private line's significant packets."""

PLATES = {
    "terminals": (
        " .--------.            .--------.",
        " |    >_  |            |  _<    |",
        " |________|            |________|",
        "   _|__|_                _|__|_",
        "  /______\\o============o/______\\",
    ),
    "envelope": (
        " +-------------------------------+",
        " |\\        PRIVATE COPY         /|",
        " | \\                           / |",
        " |  \\-----------<3------------/  |",
        " +-------------------------------+",
    ),
    "chips": (
        "  ||||||||           ||||||||",
        " +--------+          +--------+",
        " |  CACHE |==========|  SAVE  |",
        " +--------+          +--------+",
        "  ||||||||           ||||||||",
    ),
    "rose": (
        "       ██  ██",
        "      ██ ██ ██",
        "       ██████",
        "         ██    ▄▄",
        "     ▀▀▀ ██ ▄▀",
        "         ██▀",
    ),
    "floppies": (
        " .----------.      .----------.",
        " |   [  ]   |      |   [  ]   |",
        " | .------. |      | .------. |",
        " | |  YOU | |      | |  ME  | |",
        " |_|______|_|      |_|______|_|",
    ),
}


def romance_plate(name, width, beat=None):
    rows = PLATES.get(name, ())
    if not rows or max(map(len, rows)) > width:
        return ()
    if name == "terminals" and beat is not None:
        cable = rows[-1]
        cell = cable.index("=") + beat % cable.count("=")
        return (*rows[:-1], cable[:cell] + "*" + cable[cell + 1:])
    return rows
