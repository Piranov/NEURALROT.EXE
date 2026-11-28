"""A small, in-memory Linux shell. Input is parsed as data and stays in this module."""

import posixpath
import random
import re
import shlex
import time
from collections import Counter, deque

from .backend import BackendError, ModelMissing
from .engine import read_segment
from .text import bounded_text, clean

USER = "r00t"
HOME = "/home/r00t"
HOST = "blackbox"
PATH = re.compile(r"[A-Za-z0-9_.~/-]{1,72}")
WORD = re.compile(r"[a-z0-9][a-z0-9.+-]{0,45}", re.I)
PACKAGE = re.compile(r"(?:hack|skill|ram|internet|wifi|password|root)[a-z0-9.-]*|"
                     r"(?:linux|ubuntu)-(?:pro|ultimate|elite|plus|hacker|booster)|tree|bash|coreutils|python3")
SYNTAX = re.compile(r"""[\w ./~"'#:+=@>\-]{1,110}""", re.ASCII)
REAL_TARGET = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b|\b[a-z0-9-]+\.(?:com|net|org|edu|gov|io|onion)\b", re.I)
COMMENT = re.compile(r"# (?:wtf|why doesn'?t this work|linux is broken|worked on youtube|shit|fuck|oh|now what)", re.I)
TYPOS = {"sodu", "suod", "sduo", "sl", "lss", "pws", "ccd", "catt", "ect", "pyhton3", "chomd",
         "mkidr", "dowload", "apt-gett", "instal", "systmctl", "mkae", "hack", "hacker", "hacktool", "download", "whichh"}
PROGRAMS = {"cd", "ls", "pwd", "mkdir", "touch", "cat", "echo", "python3", "apt", "apt-get", "apt-cache",
            "sudo", "chmod", "whoami", "ip", "make", "gcc", "systemctl", "free", "tree"}
ENTRIES = 48
OUTPUT_LIMIT = 6000
DIRS = {"/", "/home", HOME, HOME + "/Downloads", HOME + "/Documents", "/etc", "/usr", "/usr/bin", "/var",
        "/var/log", "/tmp", "/root"}
FILES = {
    HOME + "/.bashrc": "# ~/.bashrc\n",
    HOME + "/notes.txt": "todo\ninstall tools\n",
    HOME + "/Downloads/internet.txt": "www\n",
    HOME + "/Documents/check.py": "print('ready')\n",
    "/etc/hostname": HOST + "\n",
    "/etc/debian_version": "12.5\n",
    "/var/log/boot.log": "Reached target Multi-User System.\n",
}
OBJECTIVES = (
    ("Wants an apt package to make him a hacker.", ("sodu apt install hacker", "sudo apt install hacker",
                                                    "sudo apt install hacker-pro", "sudo apt install hacktool",
                                                    "apt-cache search skill", "whichh")),
    ("Thinks the internet is a script or a directory.", ("python3 internet.py", "cd /internet", "mkdir ~/internet",
                                                        "cd ~/internet", "python3 .", "ls ~/Downloads")),
    ("Thinks permissions are something you can unlock with a filename.", ("cd /root", "cat /root/password",
               "chmod +x ~/notes.txt", "chmod 7777 ~/notes.txt", "ls -l ~/notes.txt", "whoami")),
    ("Forgot where he saved his script and opens the wrong files.", ("pws", "pwd", "cd ~/Downloads", "cat internet.py",
                   "python3 internet.txt", "python3 ~/Documents/check.py")),
    ("Mistakes the name of a network interface for an executable.", ("ip link show", "ip link show internet",
                                "ip addr show wifi0", "ip link show enp0s3", "cd /network", "ls /")),
    ("Thinks downloading more RAM is a package installation.", ("free -m", "sudo apt install ram",
                                      "sudo apt install ram-32gb", "free --upgrade", "mkdir ~/memory", "free")),
    ("Tries to compile a program that he hasn't created.", ("make", "gcc hacker.c", "touch ~/hacker.c",
                                "gcc ~/program.c", "python3 ~/hacker.c", "ls -l ~/hacker.c")),
    ("Thinks that installing a distribution will add a command named linux.", ("sudo apt install linux-pro",
                "sudo apt install ubuntu-ultimate", "cd /linux", "cat /etc/debian_version", "whoami")),
    ("Tries to start a service he invented.", ("systemctl status internet.service", "systemctl status hackerd",
                "systemctl start wifi-booster.service", "cat /var/log/boot.log", "systemctl status skill.service")),
    ("Confuses a file with the program that should launch it.", ("echo access granted > ~/access.txt", "python3 ~/access.txt",
                "cd ~/access.txt", "cat ~/access.txt", "mkdir ~/access.txt", "ls -l ~/access.txt")),
)


def parse_command(value):
    command = clean(value).strip()
    if not SYNTAX.fullmatch(command) or REAL_TARGET.search(command):
        return "", []
    if command.startswith("#"):
        return (command, []) if COMMENT.fullmatch(command) else ("", [])
    try:
        words = shlex.split(command)
    except ValueError:
        return "", []
    if not words:
        return "", []
    verb, *args = words
    # Shell operators, substitutions and unlisted tools have no dispatch path.
    if verb not in PROGRAMS | TYPOS:
        if len(words) == 1 and PATH.fullmatch(verb) and (
            verb.startswith(("./", "~/")) or verb in ("internet.py", "notes.txt", "linux")
        ):
            return command, words
        return "", []
    if verb in ("sudo", "sodu", "suod", "sduo") and args and args[0] not in ("apt", "apt-get"):
        return "", []
    apt_args = args[1:] if verb in ("sudo", "sodu", "suod", "sduo") else args
    if apt_args[:1] == ["install"] and verb in ("apt", "apt-get", "sudo", "sodu", "suod", "sduo"):
        if any(not PACKAGE.fullmatch(arg) for arg in apt_args[1:]):
            return "", []
    if verb == "python3" and args and args[0].startswith("-"):
        return "", []
    if verb == "gcc":
        inputs, output = compiler_args(args)
        if len(inputs) > 1 or any(arg.startswith("-") for arg in inputs) or (output and output.startswith("-")):
            return "", []
    if len(args) > 14 or verb == "ls" and sum(not arg.startswith("-") for arg in args) > 1:
        return "", []
    if verb == "echo":
        if ">" in args:
            if len(args) < 2 or args[-2] != ">" or not PATH.fullmatch(args[-1]):
                return "", []
            args = args[:-2]
        if any(not re.fullmatch(r"[\w .-]{1,60}", arg, re.ASCII) for arg in args):
            return "", []
    elif ">" in command or any(not PATH.fullmatch(arg) and not re.fullmatch(r"\+[rwx]+", arg) for arg in args):
        return "", []
    return command, words


def compiler_args(args):
    if "-o" not in args:
        return args, None
    index = args.index("-o")
    output = args[index + 1] if index + 1 < len(args) else ""
    return args[:index] + args[index + 2:], output


def prompt(cwd):
    path = "~" + cwd[len(HOME):] if cwd == HOME or cwd.startswith(HOME + "/") else cwd
    return f"{USER}@{HOST}:{path}$ "


class SimulatedShell:
    def __init__(self, saved=None):
        self.cwd = HOME
        self.entries = dict.fromkeys(sorted(DIRS))
        self.entries.update(FILES)
        self.modes = {"/root": 0o700, "/tmp": 0o777}
        self.tree = False
        self.objective = self.step = 0
        self.recent = deque(maxlen=5)
        if valid_state(saved):
            self.cwd, self.entries, self.modes = saved["cwd"], dict(saved["entries"]), dict(saved["modes"])
            self.tree, self.objective, self.step = saved["tree"], saved["objective"], saved["step"]
            self.recent.extend(map(tuple, saved["recent"]))

    def snapshot(self):
        return {"schema": 1, "cwd": self.cwd, "entries": dict(self.entries), "modes": dict(self.modes),
                "tree": self.tree, "objective": self.objective, "step": self.step,
                "recent": [list(row) for row in self.recent]}

    def path(self, name):
        if name == "~" or name.startswith("~/"):
            name = HOME + name[1:]
        return "/" + posixpath.normpath(posixpath.join(self.cwd, name)).lstrip("/")

    def mode(self, path):
        return self.modes.get(path, 0o755 if self.entries[path] is None else 0o644)

    @staticmethod
    def owned(path):
        return path == HOME or path.startswith(HOME + "/") or path.startswith("/tmp/")

    def children(self, directory):
        return sorted(posixpath.basename(path) for path in self.entries if path != "/" and posixpath.dirname(path) == directory)

    def inaccessible(self, path):
        parent = posixpath.dirname(path)
        while parent != "/":
            if parent == "/root" or parent in self.entries and not self.mode(parent) & 0o100:
                return True
            parent = posixpath.dirname(parent)
        return False

    def run(self, value):
        command, words = parse_command(value)
        if not command:
            raise ValueError("invalid simulated command")
        if not words:
            return ""
        verb, *args = words
        if verb in ("pwd", "whoami") and not args:
            return self.cwd if verb == "pwd" else USER
        if verb == "cd":
            if len(args) > 1:
                return "bash: cd: too many arguments"
            name = args[0] if args else HOME
            path = self.path(name)
            if self.inaccessible(path) or path == "/root" or path in self.entries and not self.mode(path) & 0o100 and self.entries[path] is None:
                error = "Permission denied"
            elif path not in self.entries:
                error = "No such file or directory"
            elif self.entries[path] is not None:
                error = "Not a directory"
            else:
                self.cwd = path
                return ""
            return f"bash: cd: {name}: {error}"
        if verb == "ls":
            return self.ls(args)
        if verb in ("mkdir", "touch", "cat", "python3", "chmod", "echo"):
            return self.file_command(verb, args)
        if verb in ("sudo", "apt", "apt-get", "apt-cache"):
            return self.apt(verb, args)
        if verb == "ip":
            iface = args[2] if len(args) == 3 else ""
            if len(args) not in (2, 3) or args[:2] not in (["link", "show"], ["addr", "show"]):
                return "Usage: ip [ OPTIONS ] OBJECT { COMMAND | help }"
            links = {
                "lo": "1: lo: <LOOPBACK,UP,LOWER_UP> mtu 65536 state UNKNOWN mode DEFAULT\n    link/loopback 00:00:00:00:00:00",
                "enp0s3": "2: enp0s3: <BROADCAST,MULTICAST> mtu 1500 state DOWN mode DEFAULT\n    link/ether 02:00:00:00:00:03",
            }
            if iface:
                return links.get(iface, f'Device "{iface}" does not exist.')
            return "\n".join(links.values())
        if verb == "free":
            if args not in ([], ["-m"], ["-h"]):
                return f"free: unrecognized option '{args[0]}'\nTry 'free --help' for more information."
            values = ("           1974         308        1074          12         591        1527" if args == ["-m"]
                      else "          1.9Gi       308Mi       1.0Gi        12Mi       591Mi       1.5Gi" if args == ["-h"]
                      else "        2021376      315392     1099776       12288      606208     1563648")
            return ("               total        used        free      shared  buff/cache   available\n"
                    "Mem:  " + values + "\nSwap:             0           0           0")
        if verb == "systemctl":
            if len(args) != 2 or args[0] not in ("status", "start") or not WORD.fullmatch(args[1]):
                return "Too few arguments." if len(args) < 2 else f"Unknown command verb '{args[0]}'."
            unit = args[1] if "." in args[1] else args[1] + ".service"
            return f"Unit {unit} could not be found." if args[0] == "status" else f"Failed to start {unit}: Unit {unit} not found."
        if verb == "make":
            return "make: *** No targets specified and no makefile found.  Stop."
        if verb == "gcc":
            inputs, output = compiler_args(args)
            if output == "":
                return "gcc: error: missing filename after '-o'"
            if not inputs:
                return "gcc: fatal error: no input files\ncompilation terminated."
            name = inputs[0]
            path = self.path(name)
            if self.inaccessible(path):
                error = "Permission denied"
            elif path not in self.entries:
                error = "No such file or directory"
            elif self.entries[path] is None:
                error = "Is a directory"
            elif not self.entries[path] and name.endswith(".c"):
                return "/usr/bin/ld: undefined reference to `main'\ncollect2: error: ld returned 1 exit status"
            else:
                error = "file format not recognized"
            return f"cc1: fatal error: {name}: {error}\ncompilation terminated."
        if verb == "tree" and self.tree:
            names = self.children(self.cwd)
            hidden = set(name for name in names if name.startswith("."))
            names = [name for name in names if name not in hidden]
            folders = sum(self.entries[self.path(name)] is None for name in names)
            return "\n".join([".", *(("└── " if i == len(names) - 1 else "├── ") + name
                                      for i, name in enumerate(names)), f"\n{folders} directories, {len(names) - folders} files"])
        if verb.startswith(("./", "~/")):
            path = self.path(verb)
            reason = ("Permission denied" if self.inaccessible(path) else "No such file or directory" if path not in self.entries
                      else "Is a directory" if self.entries[path] is None else "Permission denied")
            return f"bash: {verb}: {reason}"
        return f"bash: {verb}: command not found"

    def ls(self, args):
        flags = {char for arg in args if arg.startswith("-") for char in arg[1:]}
        targets = [arg for arg in args if not arg.startswith("-")]
        supported = {"l", "a", "h", "A", "d"}
        if flags - supported:
            option = next(arg for arg in args if arg.startswith("-") and set(arg[1:]) - supported)
            if option.startswith("--"):
                return f"ls: unrecognized option '{option}'\nTry 'ls --help' for more information."
            bad = next(char for char in option[1:] if char not in supported)
            return f"ls: invalid option -- '{bad}'\nTry 'ls --help' for more information."
        sections = []
        for name in targets or ["."]:
            path = self.path(name)
            if self.inaccessible(path) or path == "/root" or path in self.entries and (
                self.entries[path] is None and "d" not in flags and not self.mode(path) & 0o400
            ):
                sections.append(f"ls: cannot open directory '{name}': Permission denied")
                continue
            if path not in self.entries:
                sections.append(f"ls: cannot access '{name}': No such file or directory")
                continue
            directory = self.entries[path] is None and "d" not in flags
            names = self.children(path) if directory else [name]
            if directory and not flags.intersection({"a", "A"}):
                names = [entry for entry in names if not entry.startswith(".")]
            if directory and "a" in flags:
                names = [".", "..", *names]
            if "l" in flags:
                rows = [f"total {4 * len(names)}"] if directory else []
                for entry in names:
                    target = self.path(posixpath.join(path, entry)) if directory else path
                    value = self.entries[target]
                    bits = self.mode(target)
                    permission = "".join(letter if bits & (1 << (8 - i)) else "-"
                                         for i, letter in enumerate("rwxrwxrwx"))
                    owner = USER if self.owned(target) else "root"
                    size = str(len(value.encode())) if value is not None else "4.0K" if "h" in flags else "4096"
                    rows.append(f"{'d' if value is None else '-'}{permission} {2 if value is None else 1} "
                                f"{owner} {owner} {size:>4} Nov 28 11:42 {entry}")
                sections.append("\n".join(rows))
            else:
                sections.append("  ".join(names))
        return "\n".join(sections)

    def file_command(self, verb, args):
        if verb == "echo" and (len(args) < 2 or args[-2] != ">"):
            return " ".join(args)
        if verb == "mkdir" and args[:1] == ["-p"] and len(args) > 1:
            output = []
            for name in args[1:]:
                path = self.path(name)
                missing = []
                while path not in self.entries:
                    missing.append(path)
                    path = posixpath.dirname(path)
                if self.entries[path] is not None:
                    output.append(f"mkdir: cannot create directory '{name}': Not a directory")
                elif self.inaccessible(path) or path == "/root":
                    output.append(f"mkdir: cannot create directory '{name}': Permission denied")
                else:
                    for directory in reversed(missing):
                        if error := self.file_command("mkdir", [directory]):
                            output.append(error)
                            break
            return "\n".join(output)
        if verb in ("mkdir", "touch", "cat") and args and args[0].startswith("-"):
            return f"{verb}: unrecognized option '{args[0]}'\nTry '{verb} --help' for more information."
        if not args or verb == "chmod" and len(args) < 2:
            if verb == "cat":
                return ""
            if verb == "python3":
                return "Python 3.11.2\nKeyboardInterrupt"
            return f"{verb}: missing operand\nTry '{verb} --help' for more information."
        if verb == "chmod":
            bits, *args = args
            if not re.fullmatch(r"[0-7]{3}|\+[rwx]", bits):
                return f"chmod: invalid mode: '{bits}'\nTry 'chmod --help' for more information."
        output = []
        targets = args if verb in ("mkdir", "touch", "cat", "chmod") else [args[-1] if verb == "echo" else args[0]]
        for name in targets:
            path = self.path(name)
            parent = posixpath.dirname(path)
            exists = path in self.entries
            directory = exists and self.entries[path] is None
            denied = self.inaccessible(path) or path == "/root"
            if verb == "cat":
                if denied or exists and not self.mode(path) & 0o400:
                    output.append(f"cat: {name}: Permission denied")
                elif not exists or directory:
                    output.append(f"cat: {name}: {'Is a directory' if directory else 'No such file or directory'}")
                else:
                    output.append(self.entries[path].rstrip("\n"))
                continue
            if verb == "python3":
                if not exists or denied or not self.mode(path) & 0o400:
                    errno, error = (13, "Permission denied") if denied or exists else (2, "No such file or directory")
                    return f"python3: can't open file '{path}': [Errno {errno}] {error}"
                if directory:
                    return f"python3: can't find '__main__' module in '{path}'"
                content = self.entries[path].strip()
                if not content or content.isdecimal():
                    return ""
                if content == "print('ready')":
                    return "ready"
                if content.isidentifier():
                    return (f'Traceback (most recent call last):\n  File "{path}", line 1, in <module>\n'
                            f"    {content}\nNameError: name '{content}' is not defined")
                line = content.splitlines()[0]
                word = line.rsplit(maxsplit=1)[-1]
                marker = " " * (len(line) - len(word) + 4) + "^" * len(word)
                return f'  File "{path}", line 1\n    {line}\n{marker}\nSyntaxError: invalid syntax'
            if verb == "chmod":
                if denied or not self.owned(path) and exists:
                    output.append(f"chmod: changing permissions of '{name}': Operation not permitted")
                elif not exists:
                    output.append(f"chmod: cannot access '{name}': No such file or directory")
                else:
                    self.modes[path] = (int(bits, 8) if bits.isdigit() else
                                        self.mode(path) | {"r": 0o444, "w": 0o222, "x": 0o111}[bits[-1]])
                continue
            action = {"mkdir": "cannot create directory", "touch": "cannot touch", "echo": ""}[verb]
            if verb == "mkdir" and exists:
                error = "File exists"
            elif denied or not self.owned(path):
                error = "Permission denied"
            elif parent not in self.entries:
                error = "No such file or directory"
            elif self.entries[parent] is not None:
                error = "Not a directory"
            elif not (self.mode(path) & 0o200 if exists else self.mode(parent) & 0o300 == 0o300):
                error = "Permission denied"
            elif verb == "echo" and directory:
                error = "Is a directory"
            elif not exists and (len(self.entries) >= ENTRIES or len(path) > 120):
                error = "No space left on device" if len(self.entries) >= ENTRIES else "File name too long"
            else:
                if verb == "echo":
                    self.entries[path] = " ".join(args[:-2]) + "\n"
                elif not exists:
                    self.entries[path] = None if verb == "mkdir" else ""
                continue
            prefix = f"bash: {name}" if verb == "echo" else f"{verb}: {action} '{name}'"
            output.append(f"{prefix}: {error}")
        return "\n".join(filter(None, output))

    def apt(self, verb, args):
        root = verb == "sudo"
        if root:
            if not args:
                return "usage: sudo -h | -K | -k | -V"
            verb, *args = args
        if args and args[0] == "search" and len(args) == 2 and verb in ("apt", "apt-cache"):
            return "tree - displays an indented directory tree, in color" if args[1] == "tree" else ""
        if args == ["update"] and verb in ("apt", "apt-get"):
            return ("Reading package lists... Done" if root else
                    "E: Could not open lock file /var/lib/apt/lists/lock - open (13: Permission denied)")
        if not args or args[0] != "install":
            return f"E: Invalid operation {args[0]}" if args else "E: You must specify a command."
        if len(args) == 1:
            return "0 upgraded, 0 newly installed, 0 to remove and 0 not upgraded."
        if not root:
            return ("E: Could not open lock file /var/lib/dpkg/lock-frontend - open (13: Permission denied)\n"
                    "E: Unable to acquire the dpkg frontend lock (/var/lib/dpkg/lock-frontend), are you root?")
        missing = [name for name in args[1:] if name not in ("tree", "bash", "coreutils", "python3")]
        if missing:
            return "\n".join(f"E: Unable to locate package {name}" for name in missing)
        installed = [name for name in args[1:] if name == "tree" and not self.tree]
        self.tree |= bool(installed)
        return ("The following NEW packages will be installed:\n  tree\nSetting up tree (2.1.0-1) ..."
                if installed else "0 upgraded, 0 newly installed, 0 to remove and 0 not upgraded.")

    def brief(self, aim):
        known = " ".join(self.children(self.cwd))[:140]
        last = "\n".join(f"{command}\n{result}" for command, result in list(self.recent)[-3:])
        return f"Current obsession: {aim}\nDirectory: {self.cwd}. Entries: {known or '(empty)'}\n{last}"


def valid_state(state):
    if not isinstance(state, dict) or type(state.get("schema")) is not int or state["schema"] != 1:
        return False
    entries, modes = state.get("entries"), state.get("modes")
    if not isinstance(entries, dict) or not DIRS <= entries.keys() or not 1 <= len(entries) <= ENTRIES:
        return False
    if any(not isinstance(key, str) or not key.startswith("/") or len(key) > 120 or clean(key) != key
           or posixpath.normpath(key) != key or (key != "/" and posixpath.dirname(key) not in entries)
           or value is not None and (not isinstance(value, str) or len(value) > 150 or clean(value) != value)
           for key, value in entries.items()):
        return False
    if any(entries[dirpath] is not None for dirpath in DIRS) or any(
        entries[posixpath.dirname(key)] is not None for key in entries if key != "/"
    ):
        return False
    cwd = state.get("cwd")
    if not isinstance(cwd, str) or cwd not in entries or entries[cwd] is not None:
        return False
    if not isinstance(modes, dict) or not modes.keys() <= entries.keys() or any(type(bits) is not int or not 0 <= bits <= 0o777 for bits in modes.values()):
        return False
    if type(state.get("tree")) is not bool or type(state.get("objective")) is not int or not 0 <= state["objective"] < 10**12:
        return False
    if type(state.get("step")) is not int or not 0 <= state["step"] <= 12:
        return False
    recent = state.get("recent")
    return isinstance(recent, list) and len(recent) <= 5 and all(
        isinstance(row, list) and len(row) == 2 and isinstance(row[0], str) and bool(row[0]) and parse_command(row[0])[0] == row[0]
        and isinstance(row[1], str) and len(row[1]) <= 150 and clean(row[1]) == row[1] and "\n" not in row[1] for row in recent
    )


def valid_scene(scene, state, command):
    if not isinstance(scene, dict) or not command or not valid_state(state) or parse_command(command)[0] != command:
        return False
    before, after, output = scene.get("before"), scene.get("after"), scene.get("output")
    return (isinstance(before, str) and before in state["entries"] and state["entries"][before] is None and after == state["cwd"]
            and isinstance(output, str) and len(output) <= OUTPUT_LIMIT and clean(output) == output
            and bool(state["recent"]) and state["recent"][-1][0] == command)


def type_command(view, text, rng):
    if not view.interactive or not view.interval:
        view.target(text)
        view.drain()
        return
    interval = view.interval
    view.interval *= rng.uniform(0.58, 1.32)
    try:
        if len(text) > 9 and rng.random() < 0.28:
            midway = rng.randrange(3, len(text) - 3)
            prefix = text[:midway]
            mistake = rng.random() < 0.38
            view.target(prefix + rng.choice("jkf") if mistake else prefix)
            view.drain()
            view.wait(rng.uniform(0.14, 0.48))
            if mistake:
                view.target(prefix)
                view.drain()
                view.wait(0.09)
        view.target(text)
        view.drain()
    finally:
        view.interval = interval


def shell_live(theme, settings, backend, archive, view, session, turns, retained, deadline):
    last = retained[-1] if retained else {}
    shell = SimulatedShell(last.get("world"))
    order = list(OBJECTIVES)
    random.Random(session).shuffle(order)
    turn = last.get("turn", 0)
    finish = turn + turns if turns else float("inf")
    start = time.monotonic() - last.get("elapsed", 0)
    failed = 0
    while turn < finish and time.monotonic() < deadline:
        turn += 1
        began = time.monotonic()
        rng = random.Random(f"{session}/{turn}")
        objective, examples = order[shell.objective % len(order)]
        notes = Counter()
        if view.take_fracture() or shell.step >= len(examples) or (
            settings.rot_enabled and shell.step >= 3 and len(set(row[0] for row in shell.recent)) <= 2
        ):
            shell.objective += 1
            shell.step = 0
            objective, examples = order[shell.objective % len(order)]
            notes["changed objective"] += 1
        brief, metrics = "", {}
        command = examples[shell.step]
        if shell.step:
            brief = shell.brief(objective)
            messages = [{"role": "system", "content": theme.explorer_prompt},
                        {"role": "user", "content": "Thinks the package manager sells computer skills."},
                        {"role": "assistant", "content": "sudo apt install skill"},
                        {"role": "user", "content": brief}]
            try:
                event, value = read_segment(backend, view, messages, ("bash", USER), 0, role="explorer",
                                            token_limit=36, finish_sentences=False)
            except ModelMissing:
                raise
            except BackendError:
                event, value = "error", ""
            if event == "missing":
                raise ModelMissing(value)
            failed = failed + 1 if event == "error" else 0
            if failed and failed % 3 == 0 and backend.private:
                backend.close()
            candidate = parse_command(value)[0] if event == "done" and not backend.output_limited else ""
            count = sum(old == candidate for old, _ in shell.recent)
            if candidate and count < 2 and (not candidate.startswith("#") or not any(
                old.startswith("#") for old, _ in shell.recent
            )):
                command, metrics = candidate, backend.stats
                notes["model command"] += 1
            else:
                notes["switched to local command"] += 1
                if count >= 2 and settings.rot_enabled:
                    shell.objective += 1
                    shell.step = 0
                    _, planned = order[shell.objective % len(order)]
                    command = planned[0]
                    notes["changed objective"] += 1
        before = shell.cwd
        output = shell.run(command)
        first = output.split("\n", 1)[0][:150]
        shell.recent.append((command, first))
        shell.step += 1
        aired = round(time.monotonic() - start, 3)
        record = {"version": 1, "id": session, "turn": turn, "theme": theme.snapshot(), "model": settings.model,
                  "role": "explorer", "format": theme.presentation, "cue": "", "text": command, "input": brief,
                  "started": aired, "elapsed": aired, "world": shell.snapshot(),
                  "linux_shell": {"before": before, "after": shell.cwd, "output": output},
                  "diagnostics": dict(notes), "metrics": metrics,
                  "presentation": {"observe": settings.mode == "observe", "typing_ms": settings.typing_ms, "glitch_chance": 0}}
        view.begin("explorer", USER, "", record)
        type_command(view, command, rng)
        record["elapsed"] = round(time.monotonic() - start, 3)
        archive.append(record)
        view.commit(record)
        if turn < finish:
            confused = any(word in first.lower() for word in ("not found", "no such", "unable", "invalid", "permission"))
            delay = settings.pause * rng.uniform(0.57, 1.7 if confused else 1.16)
            idle = (time.monotonic() - began) * (1 / settings.duty_cycle - 1)
            if failed:
                idle = max(idle, min(20, 2 ** min(5, failed - 1)))
            view.wait(max(0, min(max(delay, idle), deadline - time.monotonic())))
