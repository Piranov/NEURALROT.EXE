import re
import unicodedata

SENTENCE_END = re.compile(r"""([.!?。！？…]+)["'”’)*\]]*(?=\s|$)""")
ABBREVIATION = re.compile(r"(?i)\b(?:mr|mrs|ms|dr|st|vs|(?:[a-z]\.)+[a-z])\.$")
NUMBER_ABBREVIATION = re.compile(r"(?i)\bno\.$")
NUMBER_TAIL = re.compile(r"\s*\d")


def complete_sentences(value, *, streaming=False):
    """Keep the prefix with a plausible sentence ending."""
    end = 0
    for match in SENTENCE_END.finditer(value):
        if streaming and match.end() == len(value):
            break
        if match[1] == ".":
            if ABBREVIATION.search(value, 0, match.end(1)):
                continue
            if NUMBER_ABBREVIATION.search(value, 0, match.end(1)):
                if NUMBER_TAIL.match(value, match.end()) or (streaming and not value[match.end():].strip()):
                    continue
        end = match.end()
    return value[:end]


SIGNATURE = re.compile(
    r"\b((?i:prime minister|president|governor|minister|director|commissioner|mr\.|ms\.|dr\.)[ \t]+)"
    r"[A-Z][^\W\d_]*(?:[-'][^\W\d_]+)*(?:[ \t]+[A-Z][^\W\d_]*(?:[-'][^\W\d_]+)*){0,3}"
)


def seal_signatures(text):
    return SIGNATURE.sub(r"\1[SEALED]", text)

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


def bounded_text(value, maximum):
    return isinstance(value, str) and 0 < len(value) <= maximum and clean(value) == value and "\n" not in value
