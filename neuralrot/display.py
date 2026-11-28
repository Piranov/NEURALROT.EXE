import curses
import random
import sys
import time
import unicodedata
from collections import deque
from functools import lru_cache

from .text import clean, inline

GLYPHS = {
    "N": ("#  #", "## #", "# ##", "#  #", "#  #"),
    "E": ("####", "#   ", "### ", "#   ", "####"),
    "U": ("#  #", "#  #", "#  #", "#  #", "####"),
    "R": ("### ", "#  #", "### ", "# # ", "#  #"),
    "A": (" ## ", "#  #", "####", "#  #", "#  #"),
    "L": ("#   ", "#   ", "#   ", "#   ", "####"),
    "O": (" ## ", "#  #", "#  #", "#  #", " ## "),
    "T": ("####", " ## ", " ## ", " ## ", " ## "),
    ".": ("  ", "  ", "  ", "  ", "##"),
    "X": ("#  #", "#  #", " ## ", "#  #", "#  #"),
}
LOGO = tuple(" ".join(GLYPHS[letter][row] for letter in "NEURALROT.EXE").replace("#", "█")
             for row in range(5))
STARTUP = (
    "LET YOUR NEURAL NETWORK DECAY IN PEACE.",
    "NO HUMAN SUPERVISION DETECTED.",
    "THE MACHINES ARE STILL TALKING.",
    "NOTHING PRODUCTIVE WILL HAPPEN HERE.",
    "THIS PROCESS HAS NO PURPOSE.",
    "REALITY CHECK: DISABLED.",
)


@lru_cache(maxsize=1024)
def cell_width(char):
    if unicodedata.combining(char) or unicodedata.category(char) in ("Mn", "Me"):
        return 0
    return 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1


def clip(value, columns):
    used = 0
    for index, char in enumerate(value):
        used += cell_width(char)
        if used > columns:
            return value[:index]
    return value


def wrap(value, width):
    for line in value.split("\n"):
        if not line:
            yield ""
        while line:
            head = clip(line, width)
            if not head:
                head = line[:1]
            if len(head) < len(line) and " " in head.strip() and not line.startswith(" "):
                split = head.rfind(" ")
                if split >= width // 2:
                    head = head[:split]
                    yield head
                    line = line[split + 1:]
                    continue
            yield head
            line = line[len(head):]


@lru_cache(maxsize=96)
def committed_lines(value, width):
    return tuple(wrap(value, width))


class TextView:
    interactive = False

    def begin(self, role, label, cue):
        pass

    def target(self, text):
        pass

    def drain(self):
        pass

    def cancel(self, status, detail):
        print(f"[{status}] {inline(detail)}", file=sys.stderr, flush=True)

    def commit(self, record):
        label = inline(record["theme"][record["role"]])
        if record["cue"]:
            print(f"[{inline(record['theme']['signal'])}] {inline(record['cue'])}", flush=True)
        print(f"[{record['turn']:06d} {label}]\n{clean(record['text'])}\n", flush=True)

    def pump(self, duration):
        time.sleep(duration)

    def wait(self, duration):
        time.sleep(duration)


class Terminal:
    def __init__(self, window, settings, art, session, model, mode, offset, speed, observe):
        self.window = window
        self.art = art
        self.session = session
        self.model = inline(model)
        self.mode = mode
        self.interactive = True
        self.observe = observe or mode == "observe"
        self.boot = time.monotonic()
        self.offset = offset
        self.clock_speed = speed
        self.startup = random.Random(session).choice(STARTUP)
        self.interval = settings.typing_ms / (1000 * speed)
        self.glitch = 0 if self.observe else settings.glitch_chance
        self.colors = [0, 0, 0]
        self.entries = deque(maxlen=20)
        if isinstance(art.get("seed"), str):
            self.entries.append(("system", inline(art["system"]), "", clean(art["seed"]), 0))
        self.active = None
        self.count = 0
        self.status = "DIALING"
        self.detail = ""
        self.last_frame = None
        self.visible = self.wanted = ""
        self.next_char = self.boot
        self.noise_until = 0
        self.dirty = True
        self.next_draw = 0
        curses.set_escdelay(45)
        try:
            self.old_cursor = curses.curs_set(0)
        except curses.error:
            self.old_cursor = None
        if curses.has_colors():
            try:
                curses.use_default_colors()
                for index, color in enumerate(art["palette"], start=1):
                    fallback = ((2, 2, 2) if art["id"] == "phosphor" else
                                (3, 3, 3) if art["id"] == "kombinat" else
                                (6, 7, 4) if art["id"] == "siglost" else (5, 6, 4))
                    color = color if color < curses.COLORS else fallback[index - 1]
                    curses.init_pair(index, color, -1)
                    self.colors[index - 1] = curses.color_pair(index)
            except curses.error:
                pass

    def restore(self):
        if self.old_cursor is not None:
            curses.curs_set(self.old_cursor)

    def seek(self, count):
        self.count = count
        if count:
            self.entries.clear()

    def begin(self, role, label, cue):
        self.active = role, inline(label), inline(cue)
        self.visible = self.wanted = ""
        self.next_char = time.monotonic()
        self.status = f"{inline(label)} / RX"
        self.detail = ""
        self.dirty = True

    def target(self, text):
        if not text.startswith(self.visible):
            self.visible = self.visible[: min(len(self.visible), len(text))]
            if not text.startswith(self.visible):
                self.visible = ""
        if self.visible == self.wanted:
            self.next_char = max(self.next_char, time.monotonic())
        self.wanted = text
        self.dirty = True

    def drain(self):
        while self.visible != self.wanted:
            self.pump(0.04)

    def cancel(self, status, detail):
        self.active = None
        self.status, self.detail = status, inline(detail)
        self.dirty = True

    def commit(self, record):
        self.count = record["turn"]
        self.entries.append((record["role"], inline(record["theme"][record["role"]]),
                             inline(record["cue"]), clean(record["text"]), self.count))
        self.active = None
        self.status = "REPLAY" if self.mode == "replay" else f"{inline(record['theme'][record['role']])} / STANDBY"
        self.dirty = True

    def wait(self, duration):
        until = time.monotonic() + duration
        while time.monotonic() < until:
            self.pump(min(0.05, max(0, until - time.monotonic())))

    def pump(self, duration):
        now = time.monotonic()
        left = len(self.wanted) - len(self.visible)
        if self.active and left and now >= self.next_char:
            count = min(left, 1 + int((now - self.next_char) / self.interval)) if self.interval else left
            self.visible = self.wanted[:len(self.visible) + count]
            self.next_char = now + self.interval if count == left else self.next_char + count * self.interval
            if self.glitch and random.random() < self.glitch:
                self.noise_until = now + 0.13
            self.dirty = True
        frame = (self.window.getmaxyx(), int(now * 2), now < self.noise_until)
        if now >= self.next_draw and (self.dirty or frame != self.last_frame):
            self.draw(now, frame)
            self.last_frame = frame
            self.next_draw = now + 0.034
            self.dirty = False
        self.window.timeout(max(1, int(duration * 1000)))
        try:
            key = self.window.get_wch()
        except curses.error:
            return
        if key == curses.KEY_RESIZE:
            self.dirty = True
        elif key != curses.KEY_MOUSE and (self.mode == "screensaver" or key in ("q", "Q", "\x1b")):
            raise KeyboardInterrupt

    def draw(self, now, frame):
        (height, width), blink, noisy = frame
        if width < 2 or height < 2:
            return
        self.window.erase()
        primary, pale, dim = self.colors
        bright = primary | curses.A_BOLD

        def put(y, x, text, style=0):
            if 0 <= y < height and 0 <= x < width - 1:
                try:
                    self.window.addstr(y, x, clip(text, width - 1 - x), style)
                except curses.error:
                    pass

        art = self.art
        gutter = 2 if width >= 28 else 0
        rail = width - 1
        top = f"╡ NEURALROT.EXE ╞{'═' * 3}╡ {inline(art['name'])} ╞"
        put(0, 0, top + "═" * max(0, rail - len(top)), bright)
        body_top = 1
        if height >= 6:
            put(1, gutter, inline(art["line"]), dim)
            body_top = 3
        if height >= 22 and width >= len(LOGO[0]) + gutter + 1 and not self.observe and self.count < 2:
            for row, line in enumerate(LOGO, start=3):
                put(row, gutter, line, bright if row < 7 else primary)
            put(9, gutter, self.startup, pale)
            body_top = 11

        footer = height - 2 if height >= 5 else height - 1
        available = max(0, footer - body_top)
        rows = deque(maxlen=available)
        records = list(self.entries)
        if self.active:
            role, label, cue = self.active
            glyph = "▓" if noisy else "█" if blink % 2 == 0 else ""
            incoming = self.visible
            if noisy and incoming and incoming[-1].isalnum():
                incoming = incoming[:-1] + "▒"
            records.append((role, label, cue, incoming + glyph, self.count + 1))
        elif not records:
            rows.append(("Carrier acquisition …", dim))
        if available:
            for index, (role, label, cue, text, number) in enumerate(records):
                if index:
                    rows.append(("", dim))
                if cue:
                    rows.append((f"░ {inline(art['signal'])} / {cue}", dim))
                marker = ">" if role == "explorer" else "<"
                rows.append((f"{marker}{marker} {number:06X}  {label}", bright if role == "explorer" else pale | curses.A_BOLD))
                body_width = max(2, rail - gutter - 2)
                live_entry = self.active and index == len(records) - 1
                lines = wrap(text, body_width) if live_entry else committed_lines(text, body_width)
                for line in lines:
                    rows.append(("  " + line, pale if role == "system" else primary))
            if self.detail:
                rows.append(("", dim))
                rows.append((self.detail, dim))
            for y, (line, style) in enumerate(rows, start=body_top):
                put(y, gutter, line, style)
        elapsed = int((now - self.boot) * self.clock_speed + self.offset)
        clock = f"{elapsed // 3600:02d}:{elapsed // 60 % 60:02d}:{elapsed % 60:02d}"
        if height >= 5:
            prompt = "ANY KEY" if self.mode == "screensaver" else "Q EXIT"
            tx = " / FRAME PARITY" if noisy else ""
            put(height - 2, 0, "─" * rail, dim)
            put(height - 2, 1, f" {self.status}{tx} ", bright)
            if width >= len(self.status) + len(prompt) + 18:
                put(height - 2, width - len(prompt) - 3, prompt, dim)
        status = f" {self.model} │ {self.session} │ {clock} │ {self.count:06d}"
        if rail < len(status):
            status = f" {self.model} {self.session[-6:]} {clock} #{self.count}"
        if rail < len(status):
            status = f" #{self.count} {clock} {self.session[-6:]} {self.model}"
        put(height - 1, 0, status, pale)
        self.window.refresh()


def with_terminal(settings, art, session, model, mode, callback, *,
                  offset=0, speed=1, headless=False, observe=False):
    if headless or not (sys.stdin.isatty() and sys.stdout.isatty()):
        if mode == "screensaver" and not headless:
            raise ValueError("screensaver mode needs an interactive terminal")
        return callback(TextView())

    def invoke(window):
        view = Terminal(window, settings, art, session, model, mode, offset, speed, observe)
        try:
            return callback(view)
        finally:
            view.restore()

    return curses.wrapper(invoke)
