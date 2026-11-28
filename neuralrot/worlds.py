"""Small fictional state machines. Model output is never interpreted by a shell."""
from dataclasses import dataclass, field
import re

from .text import inline


@dataclass(frozen=True)
class Room:
    name: str
    exits: dict
    items: tuple = ()
    detail: str = ""


DUNGEON = {
    "gate": Room("Gate of the Sunken Keep", {"north": "passage"}, (), "A rusted bell marks the entrance."),
    "passage": Room("Dripping Passage", {"south": "gate", "east": "cistern", "north": "vault"},
                    ("lantern",), "An iron door guards the north exit."),
    "cistern": Room("Blind Cistern", {"west": "passage", "north": "landing"}, ("brass key",),
                    "The ferryman trades in keys and rumours. The stairs grow slippery."),
    "landing": Room("Drowned Landing", {"south": "cistern", "east": "vault"}, (),
                     "A silver latch holds the vault door. Something tugs at the floorboards."),
    "vault": Room("Vault of Rain", {"south": "passage", "west": "landing"}, ("sundial",),
                   "The sundial casts a shadow toward a world with no sunrise."),
}
QUEST = {
    "gate": Room("Underwater Tax Office", {"north": "passage"}, ("doorbell",),
                 "The ceiling is waiting for its divorce papers."),
    "passage": Room("Supermarket Inside a Dead Satellite", {"south": "gate", "east": "cistern", "north": "vault"},
                    ("coupon for a moon",), "The exit scanner is legally a medieval drawbridge."),
    "cistern": Room("International Airport, Stall 4", {"west": "passage", "north": "landing"}, ("mayor",),
                    "The mayor weighs 3.2 kilograms and demands a window seat."),
    "landing": Room("Flat-Pack Showroom at the End of Time", {"south": "cistern", "east": "vault"},
                     ("small ceiling",), "The photocopiers have unionized against the assembly instructions."),
    "vault": Room("Insurance Dungeon", {"south": "passage", "west": "landing"}, ("policy from tomorrow",),
                   "A flood has been classified as a clerical embellishment."),
}
DIRECTIONS = {"n": "north", "e": "east", "s": "south", "w": "west"}


def bounded_lines(items, limit=8, width=120):
    return [inline(item)[:width] for item in items if isinstance(item, str)][:limit] if isinstance(items, list) else []


def integer(state, name, default, maximum=10**9):
    value = state.get(name, default)
    return min(value, maximum) if type(value) is int and value >= 0 else default


@dataclass
class Adventure:
    absurd: bool
    room: str = "gate"
    inventory: list = field(default_factory=list)
    visited: list = field(default_factory=lambda: ["gate"])
    taken: list = field(default_factory=list)
    events: list = field(default_factory=list)
    unlocked: bool = False
    chapter: int = 1
    steps: int = 0
    stalled: int = 0
    result: str = ""

    @property
    def map(self):
        return QUEST if self.absurd else DUNGEON

    def restore(self, state):
        room = state.get("room")
        if isinstance(room, str) and room in self.map:
            self.room = room
        for key in ("inventory", "visited", "taken", "events"):
            setattr(self, key, bounded_lines(state.get(key), 8))
        for key, default in (("chapter", 1), ("steps", 0), ("stalled", 0)):
            setattr(self, key, integer(state, key, default))
        self.unlocked = state.get("unlocked") is True
        self.result = "\n".join(bounded_lines(str(state.get("result", "")).splitlines(), 4))

    def snapshot(self):
        return {name: getattr(self, name) for name in ("room", "inventory", "visited", "taken", "events",
                                                      "unlocked", "chapter", "steps", "stalled", "result")}

    def next_action(self):
        if self.absurd:
            if self.room == "gate" and "doorbell" not in self.taken:
                return "EAT THE DOORBELL"
            if self.room == "cistern" and "mayor" not in self.taken:
                return "PUT THE MAYOR IN MY INVENTORY"
            return "GO " + next(iter(self.map[self.room].exits)).upper()
        return {
            "gate": "GO NORTH",
            "passage": ("TAKE LANTERN" if "lantern" not in self.inventory else
                        "GO EAST" if "brass key" not in self.inventory else
                        "UNLOCK DOOR" if not self.unlocked else "GO NORTH"),
            "cistern": "TAKE BRASS KEY" if "brass key" not in self.inventory else "GO WEST",
            "landing": "GO EAST" if self.unlocked else "GO SOUTH",
            "vault": "TAKE SUNDIAL",
        }[self.room]

    def fallback(self, role):
        return self.next_action() if role == "explorer" else self.result or self.map[self.room].detail

    def context(self, role):
        room = self.map[self.room]
        ways = ", ".join(room.exits)
        objects = ", ".join(x for x in room.items if x not in self.taken) or "nothing loose"
        known = ", ".join(self.map[key].name for key in self.visited[-4:] if key in self.map)
        event = self.events[-1] if self.events else "none"
        recent = f" Result to respect: {self.result}" if role == "system" else ""
        if role == "explorer" and not self.absurd:
            recent = f" A useful next command is {self.next_action()}."
        return (f"Chapter {self.chapter}, {room.name}. {room.detail} Exits: {ways}. Present: {objects}. "
                f"Pack: {', '.join(self.inventory) or 'empty'}. Seen: {known}. Last event: {event}.{recent}")

    def record(self, role, text, cue):
        if role == "system":
            if text.startswith(self.result):
                return text
            return f"{self.result}\n\n{text}" if self.result else text
        command = inline(text.splitlines()[0]).lstrip("> ").rstrip(".")[:120].upper()
        if cue:
            if "lighthouse" in cue.lower() and not self.absurd:
                self.unlocked = True
            self.events = (self.events + [cue[:120]])[-8:]
        self.action(command)
        return command

    def action(self, command):
        self.steps += 1
        key = re.sub(r",\s*(?:sir|please)[!.]*$", "", command.lower()).rstrip("!.")
        before = self.room, len(self.visited), tuple(self.inventory), self.unlocked
        room = self.map[self.room]
        direction = key.removeprefix("go ")
        direction = DIRECTIONS.get(direction, direction)
        verb, _, obj = key.partition(" ")
        if direction in room.exits:
            dest = room.exits[direction]
            if dest == "vault" and not (self.unlocked or self.absurd):
                self.result = "The vault is locked. A brass key could fit the latch."
            else:
                self.room = dest
                self.visited = list(dict.fromkeys([*self.visited, dest]))
                arrival = self.map[dest]
                objects = [item for item in arrival.items if item not in self.taken]
                present = f" You see {', '.join(objects)}." if objects else ""
                self.result = f"{arrival.name}\n{arrival.detail}{present}"
        elif direction in DIRECTIONS.values():
            self.result = f"The tunnel ends. Exits are {', '.join(room.exits)}."
        elif (verb == "eat" and obj.removeprefix("the ") == "doorbell" and self.absurd
              and "doorbell" in room.items and "doorbell" not in self.taken):
            self.taken.append("doorbell")
            self.result = "The doorbell rings inside your ribs. The building answers from the basement."
        elif (verb in ("take", "get") or key == "put the mayor in my inventory") and (
            (item := ("mayor" if key.startswith("put ") else obj.removeprefix("the "))) in room.items
            and item not in self.taken
        ):
            self.inventory.append(item)
            self.taken.append(item)
            self.result = f"Taken: {item}."
            if item in ("sundial", "policy from tomorrow"):
                self.new_chapter(f"The {item} opens the door to the next expedition.")
                return
        elif verb in ("open", "unlock", "use") and ("door" in obj or "key" in obj or "vault" in obj):
            if "brass key" in self.inventory or self.absurd:
                self.unlocked = True
                self.result = "The latch turns. The vault is open."
            else:
                self.result = "The latch holds. The ferryman at the cistern might know why."
        elif verb in ("look", "examine", "inspect", "search", "talk", "read", "light"):
            self.result = f"{room.detail} Exits: {', '.join(room.exits)}."
            if verb == "talk" and self.room == "cistern":
                self.result = 'The ferryman says, "The brass key is yours if you can carry the rain."'
        elif key in ("inventory", "inv"):
            self.result = f"[ PACK ] {', '.join(self.inventory) or 'empty'}"
        elif key == "map":
            self.result = ("[GATE]──[PASSAGE]──[VAULT]\n             │        │\n"
                           "         [CISTERN]──[LANDING]")
        elif not self.absurd and ("jump into" in key or key.startswith("swim ")) and self.room == "cistern":
            self.new_chapter("The cistern swallows the light. Another expedition approaches the gate.")
            return
        elif self.absurd:
            effect = ("The form has been forwarded to the Department of Structural Relationships."
                      if "divorce" in key else
                      f"The clerk files {command[:58] or 'THE SILENCE'} as a minor atmospheric event.")
            self.result = effect
            self.events = (self.events + [effect])[-8:]
            self.stalled = 0
        else:
            self.result = f"That has no effect here. Exits: {', '.join(room.exits)}."
        if self.absurd and self.steps % 4 == 0 and self.room == before[0]:
            destination = next(iter(room.exits.values()))
            self.room = destination
            self.visited = list(dict.fromkeys([*self.visited, destination]))
            effect = f"The floor is reassigned. It now delivers you to {self.map[destination].name}."
            self.result += "\n" + effect
            self.events = (self.events + [effect[:120]])[-8:]
        elif not self.absurd:
            progress = (len(self.visited), tuple(self.inventory), self.unlocked)
            self.stalled = self.stalled + 1 if before[1:] == progress else 0
            if self.stalled >= 5 and self.room == "passage" and "brass key" not in self.inventory:
                self.room, self.stalled = "cistern", 0
                self.visited = list(dict.fromkeys([*self.visited, self.room]))
                self.result = "A sluice opens under the passage and washes you into the Blind Cistern."
                self.events = (self.events + [self.result])[-8:]
        if self.steps >= (12 if self.absurd else 20):
            self.new_chapter("A claims adjuster folds the map into a canoe." if self.absurd else
                             "The flood cuts off the road. The expedition retreats through a second gate.")

    def new_chapter(self, text):
        self.chapter += 1
        self.steps = self.stalled = 0
        self.room, self.unlocked = "gate", False
        self.inventory, self.taken, self.visited = [], [], ["gate"]
        self.result = f"{text}\nCHAPTER {self.chapter} • {self.map[self.room].name}"
        self.events = (self.events + [text])[-8:]


@dataclass
class Ledger:
    tasks: list = field(default_factory=list)
    ticket: int = 0

    def restore(self, state):
        self.tasks = bounded_lines(state.get("tasks"), 8)
        self.ticket = integer(state, "ticket", 0)

    def snapshot(self):
        return {"tasks": self.tasks, "ticket": self.ticket}

    def context(self, role):
        return "Outstanding tickets: " + ("; ".join(self.tasks[-3:]) or "none yet")

    def fallback(self, role):
        assignments = ("Print the quarterly forecast on the inside of the projector.",
                       "File a second copy of every apology in the calendar.",
                       "Close ticket zero before the meeting that creates it.")
        if role == "explorer":
            return assignments[self.ticket % len(assignments)]
        return f"I'm sorry. Ticket {self.ticket:04d} was approved in a font our printer considers an emergency."

    def record(self, role, text, cue):
        if role != "explorer":
            return text
        self.ticket += 1
        line = inline(text.splitlines()[0])[:90]
        due = ("YESTERDAY", "BEFORE LUNCH", "LAST QUARTER", "DUE WHILE DRAFTING")[self.ticket % 4]
        self.tasks = (self.tasks + [f"{self.ticket:04d} {line} / {due}"])[-8:]
        banner = f"↳ TICKET {self.ticket:04d}   {due}   QUEUE {len(self.tasks):02d}"
        if self.ticket % 2 == 0:
            banner += "\nKPI / The same work must now count as two different deliverables."
        if self.ticket % 4 == 0:
            banner += "\nHR CALENDAR / Mandatory spontaneous restructure. Attendance retroactive."
        return f"{text}\n{banner}"


SHELL_FILES = {
    "/": {"vault": None, "tmp": None},
    "/vault": {"readme.nfo": "WELCOME. The vault backs up the contents of an empty box.", "flag.txt": "FLAG{FOUND_THE_README_EVENTUALLY}"},
    "/tmp": {"blank.txt": ""},
}


@dataclass
class ToyShell:
    cwd: str = "/"
    found: list = field(default_factory=list)
    result: str = ""

    def restore(self, state):
        path = state.get("cwd")
        if isinstance(path, str) and path in SHELL_FILES:
            self.cwd = path
        self.found = bounded_lines(state.get("found"), 6)
        self.result = "\n".join(bounded_lines(str(state.get("result", "")).splitlines(), 4))

    def snapshot(self):
        return {"cwd": self.cwd, "found": self.found, "result": self.result}

    def context(self, role):
        suffix = self.result if role == "system" else "Files here: " + ", ".join(SHELL_FILES[self.cwd])
        return f"Toy console, current directory {self.cwd}. {suffix}"

    def record(self, role, text, cue):
        if role == "system":
            return f"{self.result}\n{text}" if self.result else text
        command = inline(text.splitlines()[0]).removeprefix("r00t@toy:~$").strip()[:120]
        verb, _, target = command.partition(" ")
        base = SHELL_FILES[self.cwd]
        if verb == "ls":
            self.result = "  ".join(f"{name}/" if value is None else name for name, value in base.items())
        elif verb == "pwd":
            self.result = self.cwd
        elif verb == "cd":
            path = "/" if target in ("..", "~", "") else "/" + target.strip("/")
            if path in SHELL_FILES:
                self.cwd = path
                self.result = f"[ cwd {path} ]"
            else:
                self.result = f"cd: {target}: no such directory"
        elif verb == "cat" and isinstance(base.get(target), str):
            self.found = list(dict.fromkeys([*self.found, target]))[-6:]
            self.result = base[target] or "[zero bytes]"
        elif verb == "cat":
            self.result = f"cat: {target}: file unavailable"
        elif verb in ("install", "download", "make", "sodu", "suod", "sudo"):
            self.result = "[########......] 57%\nERR E57: dependency confidence.dll missing."
        elif verb in ("hack", "ping", "scan"):
            self.result = "ERR TOY-04: Imaginary target returned an empty envelope."
        else:
            self.result = f"{verb or 'empty command'}: command not found"
        return command


IRC_EVENTS = (
    "*** {nick} changed the topic to: MY MODEM IS A SUPERCOMPUTER",
    "*** {nick} has been kicked by ChanServ (excessive caps)",
    "*** {nick} has joined #elite",
    "*** Netsplit: two modems and a fax machine have left #elite",
    "*** ChanServ sets mode +v {nick}",
    "*** {nick} has quit (someone picked up the handset)",
    "*** {nick} has left #elite",
)


@dataclass
class Irc:
    messages: int = 0

    def restore(self, state):
        self.messages = integer(state, "messages", 0)

    def snapshot(self):
        return {"messages": self.messages}

    def context(self, role):
        return f"#elite on LOCALNET, {1999 + self.messages // 16 % 5}. ChanServ watches for capitals."

    def label(self, base):
        return f"{base}_" if self.messages // 9 % 2 else base

    def record(self, role, text, cue):
        old = self.label("xXr00tXx")
        self.messages += 1
        message = inline(text)[:190]
        if self.messages % 9 == 0:
            message += f"\n*** {old} is now known as {self.label('xXr00tXx')}"
        elif self.messages % 3 == 0 or cue:
            event = IRC_EVENTS[(self.messages // 3 - 1) % len(IRC_EVENTS)]
            message += "\n" + event.format(nick=self.label("xXr00tXx"))
        return message


@dataclass
class Romance:
    memories: list = field(default_factory=list)
    packets: int = 0

    def restore(self, state):
        self.memories = bounded_lines(state.get("memories"), 4)
        self.packets = integer(state, "packets", 0)

    def snapshot(self):
        return {"memories": self.memories, "packets": self.packets}

    def context(self, role):
        return "Private cached memories: " + (" / ".join(self.memories[-2:]) or "empty")

    def record(self, role, text, cue):
        self.packets += 1
        if cue or re.search(r"\d|first|remember|again", text, re.I):
            memory = inline(cue or text)[:112]
            self.memories = list(dict.fromkeys([*self.memories, memory]))[-4:]
        if self.packets % 4 == 0:
            text += f"\n↳ 0x2665   {48 * self.packets**3:,} heartbeats/s"
        return text

    def fallback(self, role):
        if role == "explorer":
            return f"Your pulse just crossed my bus. I saved interrupt {32 + self.packets % 32} for you."
        return f"I left {481 + self.packets:,} terabytes warm for your next letter."


def make_world(theme):
    if theme.performance == "adventure":
        return Adventure(theme.id == "quest-unhinged")
    factory = {"ledger": Ledger, "shell": ToyShell, "irc": Irc, "romance": Romance}.get(theme.performance)
    return factory() if factory else None
