"""Authoritative parser, world state and adventurer's limited view of the tapes."""

import random
import re
from collections import deque
from dataclasses import dataclass
from hashlib import blake2s

from .dungeon_content import Exit, TAPES
from .text import bounded_text, clean, complete_sentences

DIRECTIONS = dict(n="north", s="south", e="east", w="west", u="up", d="down")
SINGLES = {"look", "listen", "inventory", "score", "wait"}
VERBS = re.compile(
    r"(?:take|get|drop|examine|inspect|read|search|look under|open|unlock|light|talk to|talk|"
    r"give|use|push|pull|ring|turn|listen to|jump into|swim|cross|climb) [a-z0-9][a-z0-9 '’-]*"
)
PAIR = re.compile(r" (?:with|on|to) ")
RECALL = 12
MAX_MOVES = 160


def command_key(text):
    """Accept one parser command, including common period aliases."""
    value = clean(text).strip()
    if "\n" in value or not 0 < len(value) <= 80:
        return ""
    key = " ".join(value.lstrip("> ").rstrip(".").lower().replace("’", "'").split())
    key = re.sub(r"\b(?:the|a|an) (?=[a-z])", "", key)
    if key == "inv" or key == "i":
        return "inventory"
    if key == "l":
        return "look"
    direction = key.removeprefix("go ")
    if direction in DIRECTIONS or direction in DIRECTIONS.values():
        return "go " + DIRECTIONS.get(direction, direction)
    if key in SINGLES or VERBS.fullmatch(key):
        return key.replace("get ", "take ", 1) if key.startswith("get ") else key
    return ""


def atmosphere(text, options):
    """Only already established, whole sensory lines can reach an authored room."""
    line = clean(text).strip()
    return line if line in options and complete_sentences(line) == line else ""


@dataclass(frozen=True)
class Result:
    text: str
    success: bool = True
    air: tuple[str, ...] = ()


class Dungeon:
    def __init__(self, session, retained=None):
        self.seed = int.from_bytes(blake2s(session.encode(), digest_size=4).digest())
        self.restart(1)
        if retained and valid_state(retained):
            self.restore(retained)

    def restart(self, chapter):
        self.chapter = chapter
        self.tape = TAPES[(self.seed + chapter - 1) % len(TAPES)]
        self.room = "start"
        self.visited = {"start"}
        self.objects = {name: obj.room for name, obj in self.tape.things.items() if obj.portable}
        self.flags = set()
        self.clues = set()
        self.moves = self.stall = self.last_hint = 0
        self.health = 1
        self.ending = ""
        self.recent = deque(maxlen=RECALL)

    @property
    def inventory(self):
        return [name for name, place in self.objects.items() if place == "@pack"]

    @property
    def score(self):
        return 2 * len(self.visited) + sum(rule.points for rule in self.tape.rules if rule.flag in self.flags)

    def context_status(self):
        return {"location": self.tape.rooms[self.room].title, "score": self.score,
                "maximum": self.tape.maximum, "moves": self.moves}

    def snapshot(self):
        return {
            "schema": 1, "seed": self.seed, "chapter": self.chapter, "room": self.room, "moves": self.moves,
            "visited": sorted(self.visited), "objects": dict(self.objects), "flags": sorted(self.flags),
            "clues": sorted(self.clues), "health": self.health, "ending": self.ending, "stall": self.stall,
            "last_hint": self.last_hint, "recent": [list(entry) for entry in self.recent],
        }

    def restore(self, state):
        self.seed = state["seed"]
        self.restart(state["chapter"])
        for name in ("room", "moves", "health", "ending", "stall", "last_hint"):
            setattr(self, name, state[name])
        self.objects.update(state["objects"])
        self.visited, self.flags, self.clues = (set(state[name]) for name in ("visited", "flags", "clues"))
        self.recent.extend(map(tuple, state["recent"]))

    def exits(self, room=None):
        exits = self.tape.rooms[room or self.room].exits
        return {way: (edge if isinstance(edge, Exit) else Exit(edge)) for way, edge in exits.items()
                if not isinstance(edge, Exit) or not edge.concealed or edge.requires in self.flags}

    def visible(self, room=None):
        room = room or self.room
        return {name: obj for name, obj in self.tape.things.items()
                if self.objects.get(name, obj.room) == room and (not obj.reveal or obj.reveal in self.flags)}

    def describe(self, full=False):
        room = self.tape.rooms[self.room]
        if not full:
            return f"{room.title}\n{room.brief}"
        description = room.detail
        present = self.visible()
        if present:
            names = []
            for name in present:
                article = "the" if name in ("ferryman", "keeper") else "an" if name[0] in "aeiou" else "a"
                names.append(f"{article} {name}")
            things = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
            description += " You see " + things + "."
        exits = self.exits()
        ways = [way for way, edge in exits.items() if not edge.requires or edge.requires in self.flags]
        if ways:
            description += " You can go " + ", ".join(ways) + "."
        for way, edge in exits.items():
            if edge.requires and edge.requires not in self.flags:
                description += f" {way.capitalize()} is blocked. {edge.blocked}"
        return f"{room.title}\n{description}"

    def opening(self):
        letter = chr(65 + (self.chapter - 1) % 26)
        title = f"ADVENTURE TAPE {letter}\n{self.tape.title.upper()}"
        if self.chapter == 1:
            title = "DUNGEON//1983\n" + title
        else:
            title = f"Loading Adventure Tape {letter}...\n\n" + title
        return f"{title}\n\n{self.tape.opening}\n\n{self.describe(full=True)}"

    def rank(self):
        if self.ending == "death":
            return "Lost Traveller"
        if self.score == self.tape.maximum:
            return "Master Adventurer"
        return "Adventurer"

    def resolve(self, command):
        if self.ending:
            raise ValueError("the adventure has ended")
        self.moves += 1
        key = self.canonical(command)
        before_room, before_score = self.room, self.score
        result = self.perform(key)
        self.stall = 0 if self.score > before_score or self.ending else self.stall + 1
        self.recent.append((before_room, key, result.success, result.text.splitlines()[0][:105]))
        if self.moves >= MAX_MOVES and not self.ending:
            self.ending = "retired"
            result = Result(result.text + "\n\nYou turn back. The road home is still open.", result.success)
        if self.ending:
            result = Result(
                f"{result.text}\n\nYour score is {self.score} out of a possible {self.tape.maximum}, "
                f"in {self.moves} moves.\nYour rank is {self.rank()}.\n\nEND OF ADVENTURE",
                result.success,
            )
        return result

    def perform(self, key):
        if key.startswith("go "):
            way = key[3:]
            edge = self.exits().get(way)
            if edge is None:
                return Result("You can't go that way.", False)
            if edge.requires and edge.requires not in self.flags:
                return Result(edge.blocked, False)
            self.room = edge.room
            first = self.room not in self.visited
            self.visited.add(self.room)
            return Result(self.describe(first), air=self.tape.rooms[self.room].air if first else ())
        if key in ("look", "inventory", "score", "wait"):
            text = {
                "look": self.describe(full=True),
                "inventory": "You are carrying " + ", ".join(self.inventory) + "." if self.inventory else "You are empty-handed.",
                "score": f"Your score is {self.score} out of {self.tape.maximum}, in {self.moves} moves.",
                "wait": "Time passes.",
            }
            return Result(text[key])
        visible = self.visible()
        here = visible | {name: self.tape.things[name] for name in self.inventory}
        for rule in self.tape.rules:
            if rule.room not in ("", self.room) or key not in rule.commands:
                continue
            # Room-specific rules can describe an absent second object precisely.
            target = key.split(" ", 1)[-1]
            named = PAIR.split(target)
            if not rule.room and not any(name in here for name in named):
                break
            if rule.flag and rule.flag in self.flags:
                if key.startswith(("examine ", "inspect ")):
                    return Result(self.detail(target))
                return Result("You have already done that.", False)
            if not self.meets(rule.requires):
                return Result(rule.otherwise, False)
            if rule.flag:
                self.flags.add(rule.flag)
            self.clues.update(rule.clue)
            if rule.give:
                self.objects[rule.give] = "@placed"
            if rule.receive:
                self.objects[rule.receive] = "@pack"
            self.ending = rule.ending
            self.health = int(rule.ending != "death")
            return Result(rule.text)
        if key == "listen":
            return Result("For a moment you hear only your own breathing.")
        verb, _, target = key.partition(" ")
        if target in here:
            obj = here[target]
            if verb == "take":
                if target in self.inventory:
                    return Result("You already have it.", False)
                if obj.portable:
                    self.objects[target] = "@pack"
                    return Result("Taken.")
                return Result("It is fixed in place.", False)
            if verb == "drop" and target in self.inventory:
                light_flag = {"lantern": "lamp-lit", "hand lamp": "lamp-charged"}.get(target)
                if light_flag in self.flags:
                    return Result("You keep hold of your only light.", False)
                self.objects[target] = self.room
                return Result("Dropped.")
            if verb in ("examine", "inspect"):
                return Result(self.detail(target))
            if key == "open iron door":
                return Result("The iron door is open." if "vault-open" in self.flags else "The iron door is locked.",
                              "vault-open" in self.flags)
            return Result("Nothing happens.", False)
        return Result("You don't see that here." if target else "I don't understand that command.", False)

    def detail(self, name):
        if name == "hand lamp" and "lamp-charged" in self.flags:
            return "The hand lamp is lit."
        if name == "iron door" and "vault-open" in self.flags:
            return "The iron door stands open."
        if name == "winch" and "bridge-open" in self.flags:
            return "The winch holds the bridge chain taut."
        if name == "lens bracket" and "lens-fitted" in self.flags:
            return "The meridian lens is held fast between the springs."
        if name == "lower lever" and "platform-raised" in self.flags:
            return "The counterweight hangs from the lever's chain."
        if name == "lens case" and "case-open" in self.flags:
            return "The lid is open."
        if name == "lantern" and "lamp-lit" in self.flags:
            return "The lantern is lit."
        return self.tape.things[name].detail

    def meets(self, requirements):
        return all((req[1:] in self.inventory if req.startswith("+") else req in self.flags)
                   for req in requirements)

    def canonical(self, command):
        here = set(self.visible()) | set(self.inventory)
        return self.identify(command_key(command), here)

    def player_command(self, response, suggestions):
        command = self.canonical(response)
        if not command:
            return ""
        # A remembered mistake can be retried after new evidence or equipment.
        if self.stall and any(
            place == self.room and key == command and not ok
            for place, key, ok, _ in list(self.recent)[-min(self.stall, 4):]
        ):
            return ""
        if command in suggestions:
            return command
        if command.startswith("go ") and self.tried(self.room, command):
            return ""
        if self.stall >= 2 and command not in self.opportunities(self.room):
            return ""
        return command

    @staticmethod
    def identify(key, here):
        """Resolve abbreviated nouns only when the object is present or carried."""
        for verb in ("look under", "talk to", "listen to", "jump into", "examine", "inspect", "take", "drop",
                     "read", "search", "open", "unlock", "light", "talk", "give", "use", "push", "pull",
                     "ring", "turn", "cross", "climb", "swim"):
            prefix = verb + " "
            if not key.startswith(prefix):
                continue
            words = re.split(r"( (?:with|on|to) )", key[len(prefix):])
            for index in range(0, len(words), 2):
                noun = words[index]
                if noun not in here:
                    matches = [name for name in here if name.endswith(" " + noun)]
                    if not matches:
                        matches = [name for name in here if name.startswith(noun + " ")]
                    if len(matches) == 1:
                        words[index] = matches[0]
            return ("talk to " if verb == "talk" else prefix) + "".join(words)
        return key

    def tried(self, room, command):
        return sum((place, key) == (room, command) for place, key, _, _ in self.recent)

    def opportunities(self, room):
        visible = self.visible(room)
        known = set(visible) | set(self.inventory)
        choices = {}
        for way, exit in self.exits(room).items():
            if exit.room not in self.visited and (not exit.requires or exit.requires in self.flags):
                choices[f"go {way}"] = 8
        for name, obj in visible.items():
            if obj.portable:
                choices[f"take {name}"] = 8 if name not in ("scriber", "silver groat") else 5
            if not obj.verbs:
                continue
            for verb in obj.verbs:
                choices[f"{verb} {name}"] = 7
        for name in self.inventory:
            for verb in self.tape.things[name].verbs:
                choices.setdefault(f"{verb} {name}", 7)
        for clue in self.clues:
            rule = next((rule for rule in self.tape.rules if clue in rule.commands and rule.room in ("", room)), None)
            # A clue opens a line of enquiry once its named objects are known.
            if rule and all(name in known for name in PAIR.split(clue.split(" ", 1)[1])):
                choices[clue] = 10
        for command in list(choices):
            rule = next((rule for rule in self.tape.rules if command in rule.commands and rule.room in ("", room)), None)
            if rule and (rule.flag in self.flags or not self.meets(rule.requires)):
                # A missing prerequisite remains a valid experiment on the player's first attempt.
                if rule.flag in self.flags or self.tried(room, command):
                    choices.pop(command)
                    continue
                choices[command] = min(choices[command], 4)
            elif rule and rule.flag:
                choices[command] = max(choices[command], 9)
            if self.tried(room, command) and (not rule or not rule.flag):
                choices.pop(command)
        return {command: rank - 5 * self.tried(room, command) for command, rank in choices.items()}

    def route_choices(self):
        """Look for new opportunities through routes the player has actually walked."""
        routes = deque([(self.room, "", 0)])
        seen = {self.room}
        choices = {}
        neighbors = {}
        while routes:
            room, first, distance = routes.popleft()
            for command, rank in self.opportunities(room).items():
                candidate = first or command
                choices[candidate] = max(choices.get(candidate, -100), rank - distance)
            for way, exit in self.exits(room).items():
                if (exit.requires and exit.requires not in self.flags) or exit.room not in self.visited:
                    continue
                command = "go " + way
                if not distance:
                    neighbors[command] = -2
                if exit.room not in seen:
                    routes.append((exit.room, first or command, distance + 1))
                    seen.add(exit.room)
        for command, rank in neighbors.items():
            choices.setdefault(command, rank)
        return choices or {"look": 0}

    def suggestions(self):
        rng = random.Random(f"{self.seed}/{self.chapter}/{self.moves}")
        routes = {command: rank - 2 * self.tried(self.room, command) if command.startswith("go ") else rank
                  for command, rank in self.route_choices().items()}
        best = max(routes.values())
        return sorted((key for key in routes if routes[key] >= best - 2),
                      key=lambda key: (routes[key], rng.random()), reverse=True)[:4]

    def situation(self, suggestions, reconsider=""):
        room = self.tape.rooms[self.room]
        paths = []
        for way, edge in self.exits().items():
            if edge.requires and edge.requires not in self.flags:
                paths.append(f"{way} (blocked)")
            elif edge.room in self.visited:
                paths.append(f"{way} ({self.tape.rooms[edge.room].title})")
            else:
                paths.append(f"{way} (unexplored)")
        recent = "; ".join(text for _, _, _, text in list(self.recent)[-3:])
        clues = ", ".join(command.upper() for command in sorted(self.clues)
                          if not any(command in rule.commands and rule.flag in self.flags for rule in self.tape.rules))
        failures = ", ".join(dict.fromkeys(key.upper() for place, key, ok, _ in self.recent
                                           if place == self.room and key and not ok))
        possibilities = " / ".join(key.upper() for key in suggestions)
        return (f"{self.tape.opening}\n{room.title}. {room.brief}\nExits: {', '.join(paths)}.\n"
                f"Here: {', '.join(self.visible()) or 'nothing loose'}. "
                f"Carrying: {', '.join(self.inventory) or 'nothing'}.\n"
                f"Recent results: {recent or 'none'}. Failed here: {failures or 'none'}.\n"
                f"Leads: {clues or 'none'}. {reconsider}\nTry one of: {possibilities}")

    def loop(self):
        trail = list(self.recent)
        local = [key for place, key, ok, _ in trail[-6:] if place == self.room and not ok]
        if any(local.count(key) >= 2 for key in local):
            return "repeated unsuccessful command"
        rooms = [place for place, _, _, _ in trail[-6:]]
        if len(rooms) == 6 and len(set(rooms)) == 2 and rooms[::2] == rooms[:1] * 3 and rooms[1::2] == rooms[1:2] * 3:
            return "two-room loop"
        observations = [key for _, key, _, _ in trail[-6:]
                        if key.startswith(("examine ", "inspect ", "search ", "read ")) or key == "look"]
        if any(observations.count(key) >= 2 for key in observations):
            return "repeated inspection"
        if self.stall >= 6:
            return "unused equipment or unexplored exits"
        return ""

    def reconsider(self, suggestions):
        command = suggestions[0]
        if command.startswith("go "):
            way = command[3:]
            return f"From the {way}, you hear a faint echo."
        if command.startswith("use "):
            return "You turn over the contents of your pack."
        if command.startswith(("take ", "read ", "search ", "push ", "open ")):
            name = command.partition(" ")[2]
            return f"Your eye returns to the {name}."
        return "You pause to consider what you have learned."


def valid_state(raw):
    if not isinstance(raw, dict) or type(raw.get("schema")) is not int or raw["schema"] != 1:
        return False
    for field, minimum, maximum in (("seed", 0, 2**32 - 1), ("chapter", 1, 2**31), ("moves", 0, MAX_MOVES),
                                    ("stall", 0, MAX_MOVES), ("last_hint", 0, MAX_MOVES), ("health", 0, 1)):
        value = raw.get(field)
        if type(value) is not int or not minimum <= value <= maximum:
            return False
    tape = TAPES[(raw["seed"] + raw["chapter"] - 1) % len(TAPES)]
    if not isinstance(raw.get("room"), str) or raw["room"] not in tape.rooms:
        return False
    if raw.get("ending") not in ("", "won", "death", "retired") or (raw["health"] == 0) != (raw["ending"] == "death"):
        return False
    for field, options in (("visited", tape.rooms), ("flags", {r.flag for r in tape.rules if r.flag}),
                           ("clues", {c for r in tape.rules for c in r.clue})):
        values = raw.get(field)
        if not isinstance(values, list) or len(values) > len(options) or any(
                not isinstance(value, str) or value not in options for value in values):
            return False
        if len(values) != len(set(values)):
            return False
    objects = raw.get("objects")
    if not isinstance(objects, dict) or objects.keys() != {name for name, obj in tape.things.items() if obj.portable}:
        return False
    if any(not isinstance(place, str) or (place not in tape.rooms and place not in ("@pack", "@placed"))
           for place in objects.values()):
        return False
    earned = [rule for rule in tape.rules if rule.flag in raw["flags"]]
    placed = {rule.give for rule in earned if rule.give}
    if any((place == "@placed") != (name in placed) for name, place in objects.items()):
        return False
    if any(rule.ending == "won" for rule in earned) != (raw["ending"] == "won"):
        return False
    if any(obj.reveal and obj.reveal not in raw["flags"] and objects[name] != obj.room
           for name, obj in tape.things.items() if obj.portable):
        return False
    recent = raw.get("recent")
    return (raw["room"] in raw["visited"] and raw["last_hint"] <= raw["moves"] and raw["stall"] <= raw["moves"]
            and isinstance(recent, list) and len(recent) <= RECALL and all(
                isinstance(entry, (list, tuple)) and len(entry) == 4 and isinstance(entry[0], str)
                and entry[0] in tape.rooms and isinstance(entry[1], str) and len(entry[1]) <= 80
                and type(entry[2]) is bool and bounded_text(entry[3], 105) for entry in recent))


def valid_status(status, state):
    if not isinstance(status, dict) or not valid_state(state):
        return False
    tape = TAPES[(state["seed"] + state["chapter"] - 1) % len(TAPES)]
    score = 2 * len(set(state["visited"])) + sum(rule.points for rule in tape.rules if rule.flag in state["flags"])
    return (status.get("location") == tape.rooms[state["room"]].title
            and all(type(status.get(key)) is int and status[key] == expected
                    for key, expected in (("score", score), ("maximum", tape.maximum), ("moves", state["moves"]))))
