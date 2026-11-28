import errno
import json
import os
import re
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

from .art import valid_spec
from .dungeon import valid_status
from .irc_channel import valid_scene as valid_irc_scene, valid_state as valid_irc_state
from .novograd import valid_broadcast
from .paranoia import valid_feed
from .office import valid_office
from .protocol import FORMATS
from .romance import valid_scene as valid_romance_scene, valid_state as valid_romance_state
from .shell_session import valid_scene as valid_linux_shell
from .settings import PERFORMANCES, WINDOWS
from .spectrum import valid_frame

if WINDOWS:
    import ctypes
    import msvcrt
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create_file = kernel32.CreateFileW
    create_file.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                            wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    create_file.restype = wintypes.HANDLE
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = (wintypes.HANDLE,)
    close_handle.restype = wintypes.BOOL
else:
    import fcntl

SESSION_ID = re.compile(r"\d{8}T\d{6}Z-[0-9a-f]{6}")
SEGMENT_FILE = re.compile(SESSION_ID.pattern + r"\.\d{12,}\.jsonl")
MAX_RECORD = 32768


def new_id():
    return f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:6]}"


def lock_writer(handle):
    if not WINDOWS:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return
    handle.seek(0)
    try:
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError as error:
        if error.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
            raise BlockingIOError from error
        raise


def open_segment(path):
    if not WINDOWS:
        return path.open("rb")
    # A replay reader shares deletes so the writer can rotate its segment.
    generic_read = 0x80000000
    share_read_write_delete = 7
    open_existing = 3
    handle = create_file(str(path), generic_read, share_read_write_delete, None, open_existing, 0, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        descriptor = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except OSError:
        close_handle(handle)
        raise
    return os.fdopen(descriptor, "rb")


def valid(record, session):
    if not isinstance(record, dict) or record.get("version") != 1 or record.get("id") != session:
        return False
    if record.get("role") not in ("explorer", "system") or type(record.get("turn")) is not int or record["turn"] < 1:
        return False
    if any(not isinstance(record.get(key), str) for key in ("model", "text", "input", "cue")):
        return False
    duration = [record.get("started"), record.get("elapsed")]
    if any(type(value) not in (int, float) or not 0 <= value <= 1e12 for value in duration):
        return False
    if duration[0] > duration[1] or type(record.get("reset_history", False)) is not bool:
        return False
    art = record.get("theme")
    if not isinstance(art, dict) or any(not isinstance(art.get(key), str)
                                      for key in ("id", "name", "line", "explorer", "system", "signal")):
        return False
    performance = art.get("performance", "dialogue")
    if (not isinstance(performance, str) or performance not in PERFORMANCES
            or art.get("chrome", "full") not in ("full", "channel", "bare")):
        return False
    if "spectrum" in record and not valid_frame(record["spectrum"]):
        return False
    if ("broadcast" in record or performance == "novograd") and not valid_broadcast(record.get("broadcast")):
        return False
    if ("case_feed" in record or performance == "paranoia") and not valid_feed(record.get("case_feed")):
        return False
    if "linux_shell" in record or performance == "linux-shell":
        if (record["cue"] or record.get("artifact") is not None
                or not valid_linux_shell(record.get("linux_shell"), record.get("world"), record["text"])):
            return False
    if "office" in record or art.get("presentation") == "office-ledger":
        if (record["cue"] or record.get("artifact") is not None
                or not valid_office(record.get("office"), record.get("world"))):
            return False
    if "irc" in record or performance == "irc-channel":
        scene, state = record.get("irc"), record.get("world")
        if (record["cue"] or record.get("artifact") is not None or not valid_irc_scene(scene)
                or not valid_irc_state(state) or record["text"] != scene["body"] or scene["modes"] != state["modes"]):
            return False
        if {(nick, op) for nick, op, _ in scene["users"]} != {
            (state["nicks"][actor], actor in state["ops"]) for actor in state["members"]
        }:
            return False
    if "romance" in record or performance == "romance-link":
        scene, state = record.get("romance"), record.get("world")
        if (record["cue"] or record.get("artifact") is not None or not valid_romance_scene(scene)
                or not valid_romance_state(state) or scene["pair"] != [profile["name"] for profile in state["pair"]]):
            return False
    if "dungeon" in record or performance == "lost-adventure":
        if record["cue"] or record.get("artifact") is not None:
            return False
        if not valid_status(record.get("dungeon"), record.get("world")):
            return False
    if "world" in record and not isinstance(record["world"], dict):
        return False
    if any(key in record and not isinstance(record[key], str) for key in ("label", "rot_text")):
        return False
    phase = record.get("phase", {})
    if not isinstance(phase, dict) or any(key in phase and (type(phase[key]) is not int or not low <= phase[key] <= high)
                                          for key, low, high in (("strength", 1, 3), ("color", 0, 2), ("wpm", 0, 45))):
        return False
    if phase.get("wpm", 0) and not re.fullmatch(r"[.\- \n]+", record["text"]):
        return False
    palette = art.get("palette")
    if not isinstance(palette, list) or len(palette) != 3 or any(type(color) is not int or not 0 <= color <= 255 for color in palette):
        return False
    for style in (art.get("presentation", "terminal"), record.get("format", "terminal")):
        if not isinstance(style, str) or style not in FORMATS:
            return False
    if "status" in art and not isinstance(art["status"], str):
        return False
    if type(art.get("background", -1)) is not int or not -1 <= art.get("background", -1) <= 255:
        return False
    metrics = record.get("metrics", {})
    if not isinstance(metrics, dict) or any(
        key not in ("eval_count", "prompt_eval_count") or type(value) is not int or not 0 <= value < 2**31
        for key, value in metrics.items()
    ):
        return False
    artifact = record.get("artifact")
    if artifact is not None and not valid_spec(artifact):
        return False
    if not valid_rot(record):
        return False
    presentation = record.get("presentation")
    return presentation is None or (
        isinstance(presentation, dict) and type(presentation.get("observe")) is bool
        and type(presentation.get("typing_ms")) is int and 0 <= presentation["typing_ms"] <= 100
        and type(presentation.get("glitch_chance")) in (int, float) and 0 <= presentation["glitch_chance"] <= 0.1
    )


def valid_rot(record):
    plan = record.get("rot")
    if plan is not None:
        if not isinstance(plan, dict) or type(plan.get("stage")) is not int or not 1 <= plan["stage"] <= 4:
            return False
        for key, size, limit in (("reason", 8, 160), ("memories", 2, 112)):
            values = plan.get(key, [] if key == "memories" else None)
            if not isinstance(values, list) or len(values) > size or any(
                not isinstance(value, str) or len(value) > limit for value in values
            ):
                return False
    state = record.get("rot_state")
    return state is None or (
        isinstance(state, dict) and all(type(state.get(key)) is int and 0 <= state[key] <= limit
                                       for key, limit in (("stage", 4), ("until", 10**15), ("healthy", 24)))
    )


class Archive:
    def __init__(self, directory, settings):
        self.directory = directory
        self.segment = settings.segment_kib * 1024
        self.limit = settings.storage_mib * 1024 * 1024
        self.max_segments = settings.max_segments
        self.current = None
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)

    @contextmanager
    def writer(self):
        with (self.directory / ".writer.lock").open("a+b") as handle:
            try:
                lock_writer(handle)
            except BlockingIOError as error:
                raise ValueError("another NEURALROT session is already generating in this state directory") from error
            self.current = None
            self.prune()
            yield

    def segments(self, session="*"):
        return sorted(path for path in self.directory.glob(f"{session}.*.jsonl") if SEGMENT_FILE.fullmatch(path.name))

    def summaries(self):
        sessions = {}
        for path in self.segments():
            session = path.name.split(".")[0]
            try:
                sessions[session] = path.stat().st_mtime_ns
            except FileNotFoundError:
                pass
        return sorted(sessions, key=sessions.__getitem__, reverse=True)

    def records(self, session):
        if not SESSION_ID.fullmatch(session):
            raise ValueError("invalid session ID; see --list-sessions")
        for path in self.segments(session):
            try:
                handle = open_segment(path)
            except FileNotFoundError:
                continue
            with handle:
                while line := handle.readline(MAX_RECORD + 1):
                    if len(line) > MAX_RECORD:
                        break
                    if not line.endswith(b"\n"):
                        break
                    try:
                        record = json.loads(line)
                    except (ValueError, RecursionError):
                        continue
                    if valid(record, session):
                        yield record

    def append(self, record):
        data = (json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
        if len(data) > MAX_RECORD:
            raise ValueError("transcript record exceeds the size limit")
        session = record["id"]
        if self.current is None or self.current[0] != session:
            self.current = (session, None)
        path = self.current[1]
        if path is None or path.stat().st_size + len(data) > self.segment:
            path = self.directory / f"{session}.{record['turn']:012d}.jsonl"
            self.current = (session, path)
        if path.exists():
            with path.open("rb+") as handle:
                handle.seek(0, 2)
                end = handle.tell()
                if end:
                    handle.seek(max(0, end - MAX_RECORD))
                    offset = handle.tell()
                    tail = handle.read()
                    if not tail.endswith(b"\n"):
                        handle.truncate(offset + tail.rfind(b"\n") + 1)
        with path.open("ab") as handle:
            handle.write(data)
        self.prune(path)

    def prune(self, preserve=None):
        entries = []
        for path in self.segments():
            stat = path.stat()
            entries.append((stat.st_mtime_ns, path, stat.st_size))
        remaining = sum(size for _, _, size in entries)
        count = len(entries)
        for _, path, size in sorted(entries):
            if count <= self.max_segments and remaining <= self.limit:
                break
            if path != preserve:
                path.unlink()
                remaining -= size
                count -= 1
