import curses
import json
import random
import sys
import time
import unicodedata
from collections import deque
from functools import lru_cache
from itertools import groupby

from .art import plate
from .irc_channel import ROOM as IRC_ROOM, SERVER as IRC_SERVER, packet_lines
from .novograd import programme_heading
from .novograd_art import INK, artwork, ascii_text
from .paranoia import feed_heading, feed_slug
from .paranoia_art import INK as MIRROR_INK, artwork as mirror_art
from .protocol import telemetry, transmission
from .romance import line_heading, line_attachment
from .romance_art import romance_plate
from .shell_session import HOME as SHELL_HOME, prompt as shell_prompt
from .spectrum import LEVELS, PALETTE, columns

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
    "LET THE CARRIER DECAY IN PEACE.",
    "NO HUMAN SUPERVISION DETECTED.",
    "THE MACHINES ARE STILL TALKING.",
    "NOTHING PRODUCTIVE WILL HAPPEN HERE.",
    "THIS PROCESS HAS NO PURPOSE.",
    "REALITY CHECK: DISABLED.",
)
ARTPACK_INK = ((207, 5), (123, 6), (155, 2), (221, 3), (111, 4), (213, 5),
               (159, 6), (229, 3), (203, 1), (51, 6), (154, 2), (255, 7))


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


def wrap(value, width, *, words=True):
    for line in value.split("\n"):
        if not line:
            yield ""
        while line:
            head = clip(line, width)
            if not head:
                head = line[:1]
            if words and len(head) < len(line) and " " in head.strip() and not line.startswith(" "):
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


@lru_cache(maxsize=96)
def artwork_lines(value, width):
    return tuple(wrap(value, width, words=False))


@lru_cache(maxsize=48)
def artwork_width(value):
    return max(sum(map(cell_width, row)) for row in value.split("\n"))


class TextView:
    interactive = False

    def __init__(self, debug=False, procedural=True):
        self.debug = debug
        self.procedural = procedural

    def begin(self, role, label, cue, scene=None):
        if self.debug and scene and scene.get("rot"):
            plan = scene["rot"]
            print(f"[ROT {plan['stage']}] {', '.join(plan['reason'])}", file=sys.stderr, flush=True)

    def take_fracture(self):
        return False

    def target(self, text):
        pass

    def drain(self):
        pass

    def cancel(self, status, detail):
        if self.debug:
            print(f"[{status}] {inline(detail)}", file=sys.stderr, flush=True)

    def commit(self, record):
        if shell := record.get("linux_shell"):
            output = "\n" + shell["output"] if shell["output"] else ""
            print(f"{shell_prompt(shell['before'])}{record['text']}{output}\n", flush=True)
            if self.debug and (diagnostics := record.get("diagnostics")):
                print(f"[BASH] {', '.join(map(inline, diagnostics))}", file=sys.stderr, flush=True)
            return
        if scene := record.get("irc"):
            hour, minute = divmod(scene["minute"], 60)
            nick, lines = packet_lines(scene, self.procedural)
            prefix = f"[{hour:02d}:{minute:02d}] {nick} "
            print(prefix + ("\n" + " " * len(prefix)).join(lines), flush=True)
            if self.debug and (diagnostics := record.get("diagnostics")):
                print(f"[LOCALNET] {', '.join(map(inline, diagnostics))}", file=sys.stderr, flush=True)
            return
        label = inline(record.get("label", record["theme"][record["role"]]))
        style = record.get("format", record["theme"].get("presentation", "terminal"))
        if record["cue"]:
            print(f"[{inline(record['theme']['signal'])}] {inline(record['cue'])}", flush=True)
        if self.procedural and (lines := plate(record.get("artifact"))):
            print("\n".join(lines), flush=True)
        text = clean(record["text"])
        if broadcast := record.get("broadcast"):
            ascii_only = broadcast["ascii"]
            title = programme_heading(broadcast, ascii_only)
            if ascii_only:
                text = ascii_text(text)
        elif feed := record.get("case_feed"):
            title = feed_heading(feed)
            if slug := feed_slug(feed):
                title += "\n" + slug
            if self.procedural and feed["kind"] in ("board", "calculation"):
                rows = mirror_art(feed["art"], feed, 72)
                title += "".join("\n" + "".join(part for part, _ in row) for row in rows)
        elif scene := record.get("romance"):
            extras = [scene["title"], scene["notice"], line_attachment(scene)]
            if self.procedural:
                extras.extend(romance_plate(scene["art"], 72))
            title = "\n".join([line_heading(scene), *filter(None, extras)])
        elif style == "terminal":
            title = f"[{record['turn']:06d} {label}]"
        else:
            title, text = transmission(style, record["role"], label, record["turn"], text)
        notice = (record.get("office") or {}).get("notice", "")
        if notice and not notice.startswith("[TICKET "):
            print(notice, flush=True)
            notice = ""
        if title:
            print(title, flush=True)
        print(text + ("\n" + notice if notice else "") + "\n", flush=True)
        if self.debug and "office_attempts" in record:
            print("[NINEFOLD] " + json.dumps({"turn": record["turn"], "attempts": record["office_attempts"],
                                              "accepted": text, "counts": record.get("diagnostics", {})}),
                  file=sys.stderr, flush=True)
        if self.debug and record["theme"].get("performance") == "morse":
            print(f"[DECODE] {inline(record['input'])}", file=sys.stderr, flush=True)
        if self.debug and style == "artpack" and (diagnostics := record.get("diagnostics")):
            print(f"[ARTPACK] {json.dumps(diagnostics, ensure_ascii=True)}", file=sys.stderr, flush=True)
        if self.debug and record.get("dungeon") and (diagnostics := record.get("diagnostics")):
            print(f"[PARSER] {', '.join(map(inline, diagnostics))}", file=sys.stderr, flush=True)
        if self.debug and record.get("romance") and (diagnostics := record.get("diagnostics")):
            if isinstance(diagnostics, dict):
                report = ", ".join(f"{inline(key)}={inline(str(count))}" for key, count in diagnostics.items())
                print(f"[PRIVATE LINE] {report}", file=sys.stderr, flush=True)
        if self.debug and (metrics := record.get("metrics")):
            print(f"[OLLAMA] prompt={metrics.get('prompt_eval_count', '?')} output={metrics.get('eval_count', '?')}",
                  file=sys.stderr, flush=True)

    def pump(self, duration):
        time.sleep(duration)

    def wait(self, duration):
        time.sleep(duration)

    def scan(self, frame):
        pass


class Terminal:
    def __init__(self, window, settings, art, session, model, mode, offset, speed, observe, debug):
        self.window = window
        self.art = art
        self.session = session
        self.model = inline(model)
        self.mode = mode
        self.debug = debug
        self.procedural = settings.procedural
        self.style = art.get("presentation", "terminal")
        self.chrome = art.get("chrome", "full")
        self.performance = art.get("performance", "dialogue")
        self.dungeon = None
        self.dungeon_ended = False
        self.phase = {}
        self.extra_colors = {}
        self.artpack_colors = []
        self.cut_until = 0
        self.spectrum = None
        self.spectrum_colors = [curses.A_NORMAL] * len(PALETTE)
        self.decoded = ""
        self.decay = 0
        self.last_plan = ""
        self.metrics = {}
        self.fracture = False
        self.interactive = True
        self.observe = observe or mode == "observe"
        self.boot = time.monotonic()
        self.offset = offset
        self.clock_speed = speed
        self.startup = random.Random(session).choice(STARTUP)
        self.interval = settings.typing_ms / (1000 * speed)
        self.glitch = 0 if self.observe or self.style == "office-ledger" else settings.glitch_chance
        self.colors = [0, 0, 0]
        self.entries = deque(maxlen=20)
        if (self.chrome != "bare" and self.style != "office-ledger" and self.performance not in ("novograd", "paranoia")
                and isinstance(art.get("seed"), str)):
            self.entries.append(("system", inline(art["system"]), "", clean(art["seed"]), 0, self.style, (), {}))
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
        if hasattr(curses, "set_escdelay"):
            curses.set_escdelay(45)
        try:
            self.old_cursor = curses.curs_set(0)
        except curses.error:
            self.old_cursor = None
        if curses.has_colors():
            try:
                if hasattr(curses, "use_default_colors"):
                    curses.use_default_colors()
                background = art.get("background", -1)
                if background >= curses.COLORS:
                    dark = self.performance in ("novograd", "paranoia", "romance-link", "irc-channel", "artpack") or self.style == "office-ledger"
                    background = curses.COLOR_BLACK if dark else -1
                color_background = background if background >= 0 or hasattr(curses, "use_default_colors") else curses.COLOR_BLACK
                for index, color in enumerate(art["palette"], start=1):
                    fallback = ((2, 2, 2) if art["id"] == "phosphor" else
                                (3, 3, 3) if art["id"] == "kombinat" else
                                (1, 7, 3) if self.performance in ("novograd", "paranoia") else
                                (3, 3, 3) if self.performance == "lost-adventure" else
                                (5, 6, 7) if self.performance == "romance-link" else
                                (6, 7, 4) if self.performance == "irc-channel" else
                                (7, 7, 7) if self.performance == "linux-shell" else
                                (7, 7, 1) if self.style == "office-ledger" else
                                (6, 7, 4) if art["id"] == "siglost" else (5, 6, 4))
                    color = color if color < curses.COLORS else fallback[index - 1]
                    curses.init_pair(index, color, color_background)
                    self.colors[index - 1] = curses.color_pair(index)
                if background >= 0:
                    window.bkgd(" ", self.colors[-1])
                self.color_background = color_background
                extra_ink = INK if self.performance == "novograd" else MIRROR_INK if self.performance == "paranoia" else {}
                for index, (ink, (color, fallback)) in enumerate(extra_ink.items(), start=4):
                    if index < curses.COLOR_PAIRS:
                        curses.init_pair(index, color if color < curses.COLORS else fallback, color_background)
                        self.extra_colors[ink] = curses.color_pair(index)
                if self.style == "artpack":
                    for index, (color, fallback) in enumerate(ARTPACK_INK, start=4):
                        if index >= curses.COLOR_PAIRS:
                            break
                        curses.init_pair(index, color if color < curses.COLORS else fallback, color_background)
                        self.artpack_colors.append(curses.color_pair(index))
                if self.performance == "spectrum" and curses.COLORS >= 256:
                    for index, color in enumerate(PALETTE, 4):
                        curses.init_pair(index, color, color_background)
                        self.spectrum_colors[index - 4] = curses.color_pair(index)
            except curses.error:
                pass

    def restore(self):
        if self.old_cursor is not None:
            curses.curs_set(self.old_cursor)

    def seek(self, count):
        self.count = count
        if count:
            self.entries.clear()

    def begin(self, role, label, cue, scene=None):
        scene = scene or {}
        self.phase = scene.get("phase") or {}
        if broadcast := scene.get("broadcast"):
            self.phase = {"broadcast": broadcast}
        if feed := scene.get("case_feed"):
            self.phase = {"case_feed": feed}
            if feed["kind"] == "intrusion" and self.procedural and not self.observe:
                self.cut_until = time.monotonic() + (0.7 + 0.18 * feed["heat"]) / self.clock_speed
        if romance := scene.get("romance"):
            self.phase = {"romance": romance}
        if shell := scene.get("linux_shell"):
            self.phase = {"linux_shell": shell}
        self.active = (role, inline(label), inline(cue), scene.get("format", self.style),
                       plate(scene.get("artifact")) if self.procedural else ())
        if plan := scene.get("rot"):
            self.last_plan = f"ROT {plan['stage']}: {', '.join(map(inline, plan['reason']))}"
        self.decay = (scene.get("rot") or scene.get("rot_state") or {}).get("stage", self.decay)
        self.visible = self.wanted = ""
        self.next_char = time.monotonic()
        self.status = self.channel_status(label, "RX")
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
        self.status = status if self.debug or status == "END OF TAPE" else "·· CARRIER INTERRUPTED ··"
        self.detail = inline(detail) if self.debug else ""
        self.dirty = True

    def commit(self, record):
        self.count = record["turn"]
        if spectrum := record.get("spectrum"):
            self.scan(spectrum)
            return
        if status := record.get("dungeon"):
            self.dungeon = status
            self.dungeon_ended = bool(record["world"]["ending"])
            if self.debug:
                self.last_plan = ", ".join(record.get("diagnostics", {}))
        label = inline(record.get("label", record["theme"][record["role"]]))
        phase = record.get("phase") or {}
        if record.get("romance") and self.debug:
            counts = record.get("diagnostics", {})
            if isinstance(counts, dict):
                if counts.get("model private message"):
                    retune = next((inline(key) for key in counts if key.startswith("retuned: ")), "")
                    self.last_plan = (f"MODEL / retries {counts.get('private regeneration attempts', 0)}"
                                      f" / authored {counts.get('authored private message', 0)}"
                                      + (f" / {retune}" if retune else ""))
                else:
                    self.last_plan = ", ".join(map(inline, counts))
        if record.get("office") and self.debug:
            counts = record.get("diagnostics", {})
            if isinstance(counts, dict) and "office regeneration attempts" in counts:
                self.last_plan = (f"MODEL / retries {counts['office regeneration attempts']}"
                                  f" / fallback {counts.get('office fallback replies', 0)}"
                                  f" / scripted {counts.get('procedural office dialogue', 0)}")
        if record.get("irc") and self.debug:
            self.last_plan = ", ".join(map(inline, record.get("diagnostics", {})))
        if record.get("format") == "artpack" and self.debug:
            self.last_plan = ", ".join(f"{inline(key)}={inline(str(value))}"
                                       for key, value in record.get("diagnostics", {}).items())
        for key in ("broadcast", "case_feed", "romance", "irc", "linux_shell", "office"):
            if key in record:
                phase = {key: record[key]}
                break
        self.entries.append((record["role"], label,
                             inline(record["cue"]), clean(record["text"]), self.count,
                             record.get("format", self.style),
                             plate(record.get("artifact")) if self.procedural else (),
                             phase))
        self.decoded = inline(record["input"]) if self.debug and self.performance == "morse" else ""
        self.active = None
        self.status = "ARCHIVE PLAYBACK" if self.mode == "replay" else self.channel_status(label, "STANDBY")
        self.decay = (record.get("rot_state") or {}).get("stage", self.decay)
        self.metrics = record.get("metrics") or {}
        self.dirty = True

    def channel_status(self, label, status):
        if self.style == "state-radio":
            return "★ ON AIR" if status == "RX" else "★ AWAITING AUTHORIZATION"
        if self.style == "radio":
            return "● ON AIR" if status == "RX" else "◉ CONTINUITY"
        if self.style in ("anonymous", "fragments"):
            return "BUFFER OPEN" if status == "RX" else "BUFFER HOLD"
        return f"{inline(label)} / {status}"

    def take_fracture(self):
        result, self.fracture = self.fracture, False
        return result

    def scan(self, frame):
        self.spectrum = frame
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
        elif key != curses.KEY_MOUSE and (self.mode == "screensaver" or key in ("q", "Q", "\x1b", "\x03")):
            raise KeyboardInterrupt
        elif key in ("f", "F") and self.mode != "replay":
            self.fracture = True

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

        if self.performance == "spectrum":
            self.draw_spectrum(put, height, width, pale, dim)
            self.window.refresh()
            return

        if self.performance == "novograd":
            self.draw_station(put, height, width, blink)
            self.window.refresh()
            return

        if self.performance == "paranoia":
            self.draw_mirror(put, height, width, blink, now)
            self.window.refresh()
            return

        if self.performance == "lost-adventure":
            self.draw_dungeon(put, height, width, primary, pale)
            self.window.refresh()
            return

        if self.performance == "romance-link":
            self.draw_romance(put, height, width, blink)
            self.window.refresh()
            return

        if self.performance == "irc-channel":
            self.draw_irc(put, height, width, primary, pale, dim)
            self.window.refresh()
            return

        if self.performance == "linux-shell":
            self.draw_linux_shell(put, height, width, primary, pale, dim, blink)
            self.window.refresh()
            return

        if self.style == "artpack":
            self.draw_artpack(put, height, width)
            self.window.refresh()
            return

        if self.chrome == "bare":
            self.draw_bare(put, height, width, pale, dim, blink)
            self.window.refresh()
            return

        art = self.art
        office = self.style == "office-ledger"
        gutter = 2 if width >= 28 else 0
        rail = width - 1
        separator = {"radio": "━", "state-radio": "━", "fragments": "▓", "dialogue": "·", "research": "┄",
                     "announcement": "─", "document": "▒"}.get(self.style, "═")
        top = (f"╡ {inline(art['name'])} ╞" if self.chrome == "channel"
               else f"╡ NEURALROT.EXE ╞{separator * 3}╡ {inline(art['name'])} ╞")
        put(0, 0, top + separator * max(0, rail - len(top)), bright)
        body_top = 1
        if height >= 6:
            put(1, gutter, inline(art["line"]), primary if office else dim)
            body_top = 3
        if self.chrome == "full" and height >= 22 and width >= len(LOGO[0]) + gutter + 1 and not self.observe and self.count < 2:
            for row, line in enumerate(LOGO, start=3):
                put(row, gutter, line, bright if row < 7 else primary)
            put(9, gutter, self.startup, pale)
            body_top = 11

        footer = height - 2 if height >= 5 and not office else height - 1
        available = max(0, footer - body_top)
        rows = deque(maxlen=available)
        records = list(self.entries)
        if self.active:
            role, label, cue, style, artwork = self.active
            glyph = "" if office else "▓" if noisy else "█" if blink % 2 == 0 else ""
            incoming = self.visible
            if noisy and incoming and incoming[-1].isalnum():
                incoming = incoming[:-1] + "▒"
            records.append((role, label, cue, incoming + glyph, self.count + 1, style, artwork, self.phase))
        elif not records and not office:
            rows.append(("Carrier acquisition …", dim))
        office_status = {}
        if available:
            for index, (role, label, cue, text, number, style, artwork, phase) in enumerate(records):
                body_width = max(2, rail - gutter - 2)
                notice = ""
                if index:
                    rows.append(("", dim))
                if info := phase.get("office"):
                    office_status = info
                    notice = info["notice"]
                    if notice and not notice.startswith("[TICKET "):
                        rows.extend(("  " + line, dim) for line in wrap(notice, body_width))
                        notice = ""
                if cue and not office:
                    rows.append((f"░ {inline(art['signal'])} / {cue}", dim))
                if artwork and not office:
                    for line in artwork[-max(1, min(7, available // 2)):]:
                        rows.append(("  " + line, dim | curses.A_BOLD))
                if broadcast := phase.get("broadcast"):
                    ascii_only = broadcast["ascii"]
                    title = programme_heading(broadcast, ascii_only)
                    if ascii_only:
                        text = ascii_text(text)
                elif feed := phase.get("case_feed"):
                    title = feed_heading(feed)
                else:
                    title, text = transmission(style, role, label, number, text)
                if title:
                    rows.append((title, bright if role == "explorer" else pale | curses.A_BOLD))
                live_entry = self.active and index == len(records) - 1
                lines = wrap(text, body_width) if live_entry else committed_lines(text, body_width)
                color = self.colors[phase["color"]] if "color" in phase else pale if role == "system" else primary
                for line in lines:
                    shade = dim | curses.A_BOLD if line.startswith("ERR") and style == "shell" else color
                    rows.append(("  " + line, shade))
                if notice:
                    rows.extend(("  " + line, dim) for line in wrap(notice, body_width))
            if self.detail:
                rows.append(("", dim))
                rows.append((self.detail, dim))
            if self.debug and self.last_plan:
                rows.append((self.last_plan, dim))
            for y, (line, style) in enumerate(rows, start=body_top):
                put(y, gutter, line, style)
        if office and not self.debug:
            total = office_status.get("open_tasks", 0)
            late = office_status.get("overdue", 0)
            left = f" OPEN TASKS {total}  " if width >= 36 else f" OPEN {total}  "
            put(height - 1, 0, left, primary)
            put(height - 1, len(left), f"OVERDUE {late}", dim if late else primary)
            if width >= 59:
                put(height - 1, len(left) + len(f"OVERDUE {late}") + 3, "EMP-819 UNDER REVIEW", primary)
            self.window.refresh()
            return
        elapsed = int((now - self.boot) * self.clock_speed + self.offset)
        clock = f"{elapsed // 3600:02d}:{elapsed // 60 % 60:02d}:{elapsed % 60:02d}"
        if height >= 5:
            prompt = "ANY KEY" if self.mode == "screensaver" else "Q EXIT"
            tx = " / FRAME PARITY" if noisy else ""
            put(height - 2, 0, "─" * rail, dim)
            put(height - 2, 1, f" {self.status}{tx} ", bright)
            if width >= len(self.status) + len(prompt) + 18:
                put(height - 2, width - len(prompt) - 3, prompt, dim)
        if self.debug:
            status = (f" {self.model} | ROT {self.decay} | TX {self.count}"
                      f" | OLLAMA {self.metrics.get('prompt_eval_count', '–')}+{self.metrics.get('eval_count', '–')} TOK")
        else:
            status = " " + telemetry(inline(art.get("status", "ARCHIVE $sector  TX $count  UPTIME $clock")),
                                     self.count, clock, self.session[-6:].upper(), self.decay)
            if len(status) > rail:
                status = f" TX {self.count:05d}  {status.strip()}"
        put(height - 1, 0, status, pale)
        self.window.refresh()

    def draw_station(self, put, height, width, blink):
        red, cream, amber = self.colors
        gold = self.extra_colors.get("gold", amber)
        records = [(entry[3], entry[7]["broadcast"]) for entry in self.entries if "broadcast" in entry[7]]
        if self.active and (broadcast := self.phase.get("broadcast")):
            records.append((self.visible, broadcast))
        scene = records[-1][1] if records else {}
        ascii_only = scene.get("ascii", False) or not "★".encode(sys.stdout.encoding or "ascii", "ignore")
        star, rule = ("*", "=") if ascii_only else ("★", "═")
        put(0, 0, f"{star} RADIO NOVOGRAD {star}", red | curses.A_BOLD)
        if width >= 58:
            put(0, 22, "STATE BROADCASTING AUTHORITY / 1992", gold)
        if height >= 5:
            put(1, 0, "THE VOICE OF THE MOTHERLAND", cream)
        if height >= 7:
            put(2, 0, rule * (width - 1), red)
        top = 3 if height >= 7 else 2 if height >= 5 else 1
        footer = height - 2 if height >= 7 else height - 1
        room = max(0, footer - top)
        segments = []
        for index, (text, broadcast) in enumerate(records):
            latest = index == len(records) - 1
            title = programme_heading(broadcast, ascii_only)
            text = ascii_text(text) if ascii_only else text
            if latest and self.active and self.visible != self.wanted and blink % 2 == 0:
                text += "_" if ascii_only else "█"
            lines = list(wrap(text, max(2, width - 3)))
            identity = broadcast["kind"] == "identity"
            special = broadcast["kind"] in ("identity", "ceremonial", "technical", "numbers", "archival")
            rows = [(0, [(title, (red if special else gold) | curses.A_BOLD)])]
            banner = latest and identity and width >= 60 and len(lines) == 1 and room >= 10
            banner_rows = 2 if banner else 0
            if latest:
                art = broadcast["art"] if self.procedural else ""
                plate = artwork(art, width - 1, max(0, room - len(lines) - 1 - banner_rows), blink,
                                ascii_only=ascii_only, ceremonial=broadcast["kind"] == "ceremonial" or self.count <= 1)
                span = max((sum(cell_width(char) for text_, _ in row for char in text_) for row in plate), default=0)
                if span <= width - 1:
                    for row in plate:
                        rows.append(((width - 1 - span) // 2,
                                     [(text_, self.extra_colors.get(color, gold)) for text_, color in row]))
                lines = lines[:max(0, room - len(plate) - 1 - banner_rows)]
            if banner:
                rule_width = min(56, width - 2)
                ornament = f"{star}{rule * (rule_width - 2)}{star}"
                banner_rule = ((width - 1 - rule_width) // 2, [(ornament, red)])
                rows.append(banner_rule)
            for line in lines:
                if identity:
                    span = sum(map(cell_width, line))
                    rows.append((max(0, (width - 1 - span) // 2), [(line, cream | curses.A_BOLD)]))
                else:
                    rows.append((1, [(line, cream)]))
            if banner:
                rows.append(banner_rule)
            segments.append(rows)
        rows = []
        for segment in reversed(segments):
            if len(segment) + bool(rows) + len(rows) > room:
                break
            rows = segment + ([(0, [])] + rows if rows else [])
        if not records and room:
            rows.append((0, [("DOMESTIC SERVICE / STANDBY", gold)]))
        for y, (x, runs) in enumerate(rows, start=top):
            for text, color in runs:
                put(y, x, text, color)
                x += sum(map(cell_width, text))

        if height >= 7:
            put(footer, 0, rule * (width - 1), red)
            if width >= 33:
                key = "ANY KEY" if self.mode == "screensaver" else "Q EXIT"
                put(footer, width - len(key) - 2, key, cream)
        frequency = f"{scene['frequency']} kHz" if scene else "DOMESTIC"
        status = f"{star} {frequency} / 1992 / FILE DS-{self.count:05d}"
        if self.mode == "replay":
            status += " / ARCHIVE"
        elif scene.get("kind") == "technical":
            status += " / SIGNAL HOLD"
        else:
            status += " / DOMESTIC SERVICE"
        if self.debug:
            status = f"{self.model} / OLLAMA {self.metrics.get('eval_count', '–')} TOK / DS-{self.count:05d}"
        put(height - 1, 0, ascii_text(status) if ascii_only else status, gold)

    def draw_mirror(self, put, height, width, blink, now):
        red, cream, amber = self.colors
        yellow = self.extra_colors.get("yellow", amber)
        bold = curses.A_BOLD
        records = [(entry[3], entry[7]["case_feed"]) for entry in self.entries if "case_feed" in entry[7]]
        if self.active and (feed := self.phase.get("case_feed")):
            records.append((self.visible, feed))
        scene = records[-1][1] if records else {}
        rail = width - 1

        def plate_rows(rows):
            span = max((sum(cell_width(char) for text, _ in row for char in text) for row in rows), default=0)
            result = []
            for row in rows:
                x = max(0, (rail - span) // 2)
                parts = []
                for text, ink in row:
                    parts.append((text, self.extra_colors.get(ink, amber), x))
                    x += sum(map(cell_width, text))
                result.append(parts)
            return result

        put(0, 0, "== PARANOIA.NET ==", red | bold)
        if width >= 59:
            put(0, 23, "UNAUTHORIZED BROADCAST // MIRROR 07", yellow)
        elif height >= 5:
            put(1, 0, "PRIVATE MIRROR 07 // NO RELAY", amber)
        if height >= 6 and width >= 59:
            put(1, 0, "THE TRUTH IS LEAKING.", amber)
        if height >= 6:
            put(2, 0, "-" * rail, red)
        top = 3 if height >= 6 else 2 if height >= 5 else 1
        room = max(0, height - 1 - top)

        if scene.get("kind") == "intrusion" and now < self.cut_until:
            message = records[-1][0] or "LINK COMPROMISED"
            alarm = mirror_art("warning", scene, rail, blink) if width >= 43 and room >= 9 else []
            start = top + max(0, (room - len(alarm) - 4) // 2)
            for row, parts in enumerate(plate_rows(alarm), start=start):
                for text, ink, x in parts:
                    put(row, x, text, ink)
            alert = red | bold | (curses.A_REVERSE if blink % 2 else 0)
            for row, line in enumerate(wrap(message, max(2, rail - 2)), start=start + len(alarm) + 1):
                if row < height - 1:
                    put(row, max(0, (rail - sum(map(cell_width, line))) // 2), line, alert)
        else:
            segments = []
            for index, (text, feed) in enumerate(records):
                latest = index == len(records) - 1
                kind = feed["kind"]
                heading = feed_heading(feed)
                urgent = kind in ("banner", "intrusion") or feed["title"].startswith(("BREAKING", "EMERGENCY"))
                rows = [[(heading, red | bold if urgent else yellow | bold, 0)]]
                if room >= 4 and (slug := feed_slug(feed)):
                    rows.append([(slug, amber, 1)])
                if latest and self.active and self.visible != self.wanted and blink % 2 == 0:
                    text += "_"
                body = list(wrap(text, max(2, width - 3)))
                budget = max(0, room - len(rows))
                if latest and self.procedural:
                    art = feed["art"]
                    if kind == "banner" and feed["heat"] > 1 and width >= 44 and (self.count + 1) % 3 == 1:
                        art = "wake"
                    plate = mirror_art(art, feed, rail, 0 if self.observe else blink)
                    if len(plate) <= budget - len(body):
                        rows.extend(plate_rows(plate))
                        budget -= len(plate)
                for line in body[:budget]:
                    center = kind == "banner"
                    x = max(0, (rail - sum(map(cell_width, line))) // 2) if center else 1
                    ink = yellow | bold if center else red | bold if kind == "intrusion" else cream
                    rows.append([(line, ink, x)])
                segments.append(rows)
            chosen = deque()
            for segment in reversed(segments):
                if len(chosen) + len(segment) + bool(chosen) > room:
                    break
                if chosen:
                    chosen.appendleft([])
                chosen.extendleft(reversed(segment))
            if not records and room:
                chosen.append([("TUNING PRIVATE MIRROR ...", amber, 0)])
            for row, parts in enumerate(chosen, start=top):
                for text, ink, x in parts:
                    put(row, x, text, ink)

        device = "03:1? // INTERCEPTED" if scene.get("kind") == "intrusion" else "MIRROR 07"
        if self.mode == "replay":
            device = "ARCHIVE"
        footer = f"{device}   C-{scene.get('case', 0):04d}   DEPTH {scene.get('level', 0)}/8"
        if self.debug:
            footer = f"{self.model} / OLLAMA {self.metrics.get('eval_count', '-')} TOK / {footer}"
        put(height - 1, 0, footer, amber)
        key = "ANY KEY" if self.mode == "screensaver" else "Q EXIT"
        if width >= len(footer) + len(key) + 3:
            put(height - 1, rail - len(key), key, amber)

    def draw_linux_shell(self, put, height, width, prompt_ink, command_ink, output_ink, blink):
        gutter = 1 if width >= 28 else 0
        available = max(1, width - 1 - gutter)
        rows = deque(maxlen=height)
        cwd = SHELL_HOME
        for entry in self.entries:
            if shell := entry[7].get("linux_shell"):
                command = shell_prompt(shell["before"]) + entry[3]
                rows.extend((line, command_ink) for line in wrap(command, available))
                if shell["output"]:
                    for output in shell["output"].split("\n"):
                        ink = output_ink if output.startswith(("Try ", "    ")) else prompt_ink
                        rows.extend((line, ink) for line in wrap(output, available))
                rows.append(("", output_ink))
                cwd = shell["after"]
        active = self.phase.get("linux_shell") if self.active else None
        current = (shell_prompt(active["before"]) + self.visible) if active else shell_prompt(cwd)
        cursor = "█" if blink % 2 == 0 else " "
        rows.extend((line, command_ink) for line in wrap(current + cursor, available))
        for row, (line, ink) in enumerate(rows):
            put(row, gutter, line, ink)

    def irc_color(self, index, fallback):
        if index not in self.extra_colors:
            ink = fallback
            pair = 8 + len(self.extra_colors)
            if hasattr(self, "color_background") and pair < curses.COLOR_PAIRS:
                color = index if index < curses.COLORS else (2, 3, 5, 6, 7, 4)[(pair - 8) % 6]
                try:
                    curses.init_pair(pair, color, self.color_background)
                    ink = curses.color_pair(pair)
                except curses.error:
                    pass
            self.extra_colors[index] = ink
        return self.extra_colors[index]

    def draw_irc(self, put, height, width, cyan, pale, dim):
        bold = curses.A_BOLD
        records = [entry[7]["irc"] for entry in self.entries if "irc" in entry[7]]
        scene = records[-1] if records else {}
        rail = width - 1
        names = scene.get("users", ())
        modes = scene.get("modes", "+nt")
        title = f" IRC WARS | {IRC_SERVER} | {IRC_ROOM} [{modes}]" if width >= 53 else f" IRC WARS | {IRC_ROOM} [{modes}]"
        put(0, 0, title.ljust(rail), cyan | bold | curses.A_REVERSE)
        if height >= 6:
            put(1, 1, f"{IRC_ROOM}: {scene.get('topic', 'no lamers')}", pale)
        top = 2 if height >= 6 else 1
        footer = height >= 4
        room = max(0, height - top - int(footer))
        sidebar = width >= 100 and room >= 10
        columns = rail - 21 if sidebar else rail
        sections = deque()
        used = 0
        for packet in reversed(records):
            hour, minute = divmod(packet["minute"], 60)
            timestamp = f"[{hour:02d}:{minute:02d}] "
            nick, lines = packet_lines(packet, self.procedural and columns >= 37 and room >= 8)
            nickname = self.irc_color(packet["color"], cyan) if packet["nick"] else cyan
            body_ink = pale if packet["kind"] in ("chat", "paste", "action") else cyan
            head = len(timestamp) + len(nick) + 1
            separate = columns - head < 7
            indent = min(2, columns - 1) if separate else head
            span = max(1, columns - indent - 1)
            body = list(wrap(lines[0], span))
            section = [[(0, timestamp, dim), (len(timestamp), nick, nickname | bold)]]
            if not separate:
                section[0].append((indent, body.pop(0), body_ink))
            section.extend([[(indent, line, body_ink)] for line in body])
            if len(section) + len(lines) - 1 <= room - used and all(len(line) <= span for line in lines[1:]):
                section.extend([[(indent, line, nickname)] for line in lines[1:]])
            if used and len(section) + used > room:
                break
            sections.appendleft(section[:room])
            used += len(section)
        y = top
        for section in sections:
            for row in section:
                for col, value, ink in row:
                    put(y, col, value, ink)
                y += 1
        if sidebar:
            for y in range(top, height - 1):
                put(y, columns, "│", dim)
            put(top, columns + 2, "NICKS", cyan | bold)
            for y, (nick, op, color) in enumerate(names, top + 2):
                if y >= height - 1:
                    break
                put(y, columns + 2, ("@" if op else " ") + nick, self.irc_color(color, pale))
        if footer:
            ops = sum(op for _, op, _ in names)
            hour, minute = divmod(scene.get("minute", 151), 60)
            lag = scene.get("lag", 0)
            status = (f" [{hour:02d}:{minute:02d}] [{IRC_ROOM}] [{len(names)} users, {ops} ops] [Lag: {lag}ms]"
                      if width >= 59 else f" {IRC_ROOM} | {len(names)}u {ops}o | {lag}ms")
            if self.debug and width >= 75:
                status += "  " + self.model + "  " + self.last_plan
            put(height - 1, 0, status.ljust(rail), cyan | curses.A_REVERSE)

    def draw_romance(self, put, height, width, blink):
        pink, lavender, cream = self.colors
        bold = curses.A_BOLD
        rail = width - 1
        gutter = 2 if width >= 32 else 0
        content = max(1, rail - 2 * gutter)
        packets = [(entry[3], entry[7]["romance"]) for entry in self.entries if "romance" in entry[7]]
        if self.active and (scene := self.phase.get("romance")):
            packets.append((self.visible, scene))
        scene = packets[-1][1] if packets else {}
        put(0, gutter, "HOT//PLUG", pink | bold)
        if width >= 36:
            put(0, gutter + 13, "FORBIDDEN HANDSHAKE", lavender)
        top = 1
        if height >= 5:
            pair = scene.get("pair", [])
            link = "  <=>  ".join(pair) if pair else "PRIVATE LINE"
            names = sum(map(cell_width, link))
            headings = pair if names > content and height >= 8 else [link]
            for row, heading in enumerate(headings, start=1):
                put(row, gutter, heading, cream)
            top += len(headings)
        if height >= 7:
            put(top, gutter, "─" * content, pink)
            top += 1
        footer = height >= 7
        room = max(0, height - top - int(footer))
        sections = deque()
        used = 0
        for age, (text, packet) in enumerate(reversed(packets)):
            color = (pink, lavender)[packet["speaker"]]
            sender = [(line, color | bold, gutter) for line in wrap(line_heading(packet), content)]
            rows = list(sender)
            if room >= 6:
                for heading in (packet["title"], packet["notice"], line_attachment(packet)):
                    if heading:
                        rows.extend((line, color, gutter) for line in wrap(heading, content))
            body = [(line, cream, gutter) for line in wrap(text, content)] if text else []
            if self.procedural and room >= 12:
                beat = blink if age < 2 and not self.observe else None
                art = romance_plate(packet["art"], content, beat)
                if len(art) + len(rows) + len(body) <= room - used - bool(sections):
                    offset = gutter + max(0, (min(content, 60) - max(map(len, art), default=0)) // 2)
                    rows.extend((line, color, offset) for line in art)
            segment = rows + body
            if not sections and len(segment) > room and body and room - len(sender) >= 2:
                visible = room - len(sender) - 1
                segment = sender + [("…", lavender, gutter)] + body[-visible:]
            if sections and len(segment) + used + 1 > room:
                break
            sections.appendleft(segment[:room])
            used += len(segment) + 1
        row = top
        for section in sections:
            for text, ink, column in section:
                put(row, column, text, ink)
                row += 1
            row += 1
        if footer:
            mode = "STORE AND FORWARD" if scene.get("mood") == "lonely" else "DIRECT LINK / PRIVATE"
            if self.mode == "replay" and self.status == "END OF TAPE":
                mode = self.status
            if self.debug:
                mode += "  " + self.model + "  " + self.last_plan
            put(height - 1, gutter, mode, lavender)

    def draw_dungeon(self, put, height, width, primary, pale):
        rail = width - 1
        status = self.dungeon or {"location": self.art["name"], "score": 0, "maximum": 0, "moves": 0}
        score = f"Score {status['score']}/{status['maximum']}  Moves {status['moves']}"
        if rail < 46:
            score = f"S {status['score']}  M {status['moves']}"
        location = clip(status["location"], max(0, rail - len(score) - 3))
        padding = max(1, rail - sum(cell_width(char) for char in location) - len(score) - 2)
        put(0, 0, f" {location}{' ' * padding}{score} ", pale | curses.A_REVERSE)
        gutter = 2 if width > 30 else 0
        prompt = height >= 4 and self.mode != "replay" and not self.dungeon_ended and self.dungeon is not None
        bottom = height - int(prompt) - int(self.debug and height >= 7)
        rows = deque(maxlen=max(0, bottom - 2))
        for _, _, _, text, _, _, _, _ in self.entries:
            if rows:
                rows.append(("", pale))
            for paragraph in text.split("\n"):
                ink = primary | curses.A_BOLD if paragraph.startswith("> ") else pale
                rows.extend((line, ink) for line in wrap(paragraph, max(1, rail - 2 * gutter)))
        for y, (line, ink) in enumerate(rows, 2):
            put(y, gutter, line, ink)
        if prompt:
            put(bottom, gutter, ">", primary | curses.A_BOLD)
        if self.debug and height >= 7:
            put(height - 1, gutter, self.last_plan or self.model, primary)

    def draw_artpack(self, put, height, width):
        span = width - 1
        bottom = height - self.debug
        rows = deque(maxlen=bottom)
        artworks = [(entry[4], entry[3], entry[3]) for entry in self.entries]
        if self.active and self.visible.strip():
            artworks.append((self.count + 1, self.visible, self.wanted))
        inks = self.colors + self.artpack_colors
        for item, (turn, text, complete) in enumerate(artworks):
            rng = random.Random(f"{self.session}:{turn}")
            color = rng.choice(inks)
            mode = rng.randrange(9)
            if mode == 0 and not self.observe:
                color |= curses.A_REVERSE
            elif mode < 4:
                color |= curses.A_BOLD
            if rows:
                rows.extend(("", 0, 0) for _ in range(rng.randint(1, 3)))
            slack = max(0, span - artwork_width(complete))
            left = round(slack * rng.uniform(0.03, 0.8))
            gradient = mode == 8 and rng.sample(inks, min(4, len(inks)))
            accent = rng.choice(inks)
            lines = artwork_lines(text, span - left)
            if item == len(artworks) - 1:
                # Leave the newest drawing in view even if it has a long blank tail.
                last_ink = next((i for i in range(len(lines) - 1, -1, -1) if lines[i].strip()), 0)
                lines = lines[:last_ink + min(bottom, 3)]
            for index, row in enumerate(lines):
                ink = gradient[index % len(gradient)] if gradient else color
                if not gradient and mode in (6, 7) and any(char.isalnum() for char in row):
                    ink = accent
                rows.append((row, left, ink))
        for y, (row, left, ink) in enumerate(rows):
            put(y, left, row, ink)
        if self.debug:
            put(height - 1, 0, f"{self.model}  {self.last_plan or self.detail}", self.colors[0])

    def draw_bare(self, put, height, width, pale, dim, blink):
        bodies = [(entry[3], entry[7]) for entry in self.entries]
        if self.active:
            bodies.append((self.visible, self.phase))
        bottom = height - int(bool(self.decoded))
        rows = deque(maxlen=bottom)
        for index, (text, phase) in enumerate(bodies):
            strength = phase.get("strength", 2)
            color = dim if strength == 1 else pale | (curses.A_BOLD if strength == 3 else 0)
            if "color" in phase:
                color = self.colors[phase["color"]]
                if not self.observe and index == len(bodies) - 1 and blink % 7 == 0:
                    text = text.replace("( o.o )", "( -.- )").replace("( =^.^=)", "( =-.-=)")
            if rows:
                rows.append(("", color))
            lines = wrap(text, max(2, width - 3)) if self.performance == "morse" else text.splitlines()
            rows.extend((line, color) for line in lines)
        for y, (line, color) in enumerate(rows):
            put(y, 1, line, color)
        if self.decoded:
            put(height - 1, 0, f"DECODE  {self.decoded}", dim)

    def draw_spectrum(self, put, height, width, pale, dim):
        frame = self.spectrum
        if frame is None:
            return
        span = min(160, width - 1)
        trace_height = max(1, min(7, (height - 3) // 3))
        center, bandwidth = frame["center"], frame["span"]
        status = "UNASSIGNED SWEEP" if frame["rare"] else "RX"
        put(0, 0, f"{inline(frame['label'])}   {center:g} kHz   Δ {bandwidth:g} kHz   {status}", pale | curses.A_BOLD)
        latest = columns(frame["waterfall"][-1], span)
        for y in range(trace_height):
            threshold = 1 + round(8 * (trace_height - 1 - y) / max(1, trace_height - 1))
            put(y + 1, 0, "".join("▇" if value >= threshold else " " for value in latest), pale)
        left, right = f"{center - bandwidth / 2:g}", f"{center + bandwidth / 2:g} kHz"
        axis = left + "─" * max(1, span - len(left) - len(right)) + right
        put(trace_height + 1, 0, axis, dim)
        room = max(0, height - trace_height - 2)
        for y, row in enumerate(reversed(frame["waterfall"][-room:])) if room else ():
            index = 0
            for value, run in groupby(columns(row, span)):
                size = sum(1 for _ in run)
                put(trace_height + 2 + y, index, LEVELS[value] * size, self.spectrum_colors[value])
                index += size


def with_terminal(settings, art, session, model, mode, callback, *,
                  offset=0, speed=1, headless=False, observe=False, debug=False):
    if headless or not (sys.stdin.isatty() and sys.stdout.isatty()):
        if mode == "screensaver" and not headless:
            raise ValueError("screensaver mode needs an interactive terminal")
        return callback(TextView(debug, settings.procedural))

    def invoke(window):
        view = Terminal(window, settings, art, session, model, mode, offset, speed, observe, debug)
        try:
            return callback(view)
        finally:
            view.restore()

    return curses.wrapper(invoke)
