import re
import unicodedata

# CSI, OSC/DCS/SOS/PM/APC and short escapes. Run over the accumulated response
# so a sequence split across network chunks is stripped before it completes.
ESCAPES = re.compile(
    r"(?:\x1b\[|\x9b)[0-?]*[ -/]*[@-~]?"
    r"|(?:\x1b[\]PX^_]|[\x90\x98\x9d\x9e\x9f])[^\x07\x1b\x9c]*(?:\x07|\x1b\\|\x9c)?"
    r"|\x1b[ -/]*[0-~]?"
)


def clean(value):
    value = ESCAPES.sub("", value).replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
    return "".join(char for char in value if char == "\n" or not unicodedata.category(char).startswith("C"))


def inline(value):
    return " ".join(clean(value).splitlines())
