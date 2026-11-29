import argparse
import curses
import itertools
import json
import random
import shutil
import signal
import sys
import time
from collections import deque
from contextlib import closing
from dataclasses import replace
from pathlib import Path

from .artpack import artpack_live
from .backend import BackendError, ModelMissing, Ollama, ServerUnavailable
from .display import with_terminal
from .dungeon_live import dungeon_live
from .engine import Dialogue, live
from .irc_channel import load_culture
from .irc_live import irc_live
from .novograd import load_station, novograd_live
from .paranoia import INTENSITIES, load_network, paranoia_live
from .performances import procedural_live, reveal_morse
from .quest import quest_live
from .romance import PRESETS, load_line
from .romance_live import romance_live
from .settings import CONFIG, ROOT, STATE, WINDOWS, load_settings, load_theme, theme_paths
from .shell_session import shell_live
from .spectrum import spectrum_live
from .text import clean, inline
from .transcript import Archive, new_id


def parser():
    cli = argparse.ArgumentParser(prog="neuralrot", description="NEURALROT.EXE · An infinitely hallucinating terminal screensaver.")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--eternal", dest="mode", action="store_const", const="eternal", help="run the full terminal indefinitely (default)")
    mode.add_argument("--observe", "--observation", dest="mode", action="store_const", const="observe", help="suppress visual corruption and use a compact header")
    mode.add_argument("--screensaver", dest="mode", action="store_const", const="screensaver", help="use the full terminal and exit on a key")
    mode.add_argument("--replay", metavar="SESSION", help="replay a session ID or 'latest'")
    mode.add_argument("--list-themes", action="store_true", help="list available environments")
    mode.add_argument("--list-sessions", action="store_true", help="list retained transcripts")
    mode.add_argument("--diagnostics", metavar="SESSION", help="print retained intervention and retry logs")
    mode.add_argument("--config", action="store_true", help="print the user config path and bundled example")
    mode.add_argument("--pull", action="store_true", help="download --model into the private Ollama cache")
    cli.add_argument("--settings", type=Path, help="read this TOML config instead of the user config")
    cli.add_argument("--theme", help="use a built-in or user theme ID")
    cli.add_argument("--random-theme", action="store_true", help="start in a randomly selected environment")
    cli.add_argument("--rotate", type=float, metavar="SECONDS", help="automatically switch worlds after this dwell time")
    cli.add_argument("--model-assist", action="store_true", help="occasionally use a model for cats or Morse")
    cli.add_argument("--model", help="use this locally installed Ollama model")
    cli.add_argument("--threads", type=int, help="number of CPU inference threads")
    cli.add_argument("--surrealism", type=float, metavar="0..1", help="adjust sampling intensity")
    cli.add_argument("--resume", metavar="SESSION", help="continue a session ID or 'latest'")
    cli.add_argument("--speed", type=float, default=1.0, help="replay speed multiplier (default 1)")
    cli.add_argument("--state-dir", type=Path, default=STATE, help="override transcript location")
    cli.add_argument("--headless", action="store_true", help="print dialogue to stdout")
    cli.add_argument("--debug", action="store_true", help="show model details and ROT decisions")
    cli.add_argument("--no-art", action="store_true", help="disable procedural plates and their sensory input")
    cli.add_argument("--intensity", choices=INTENSITIES, help="set the PARANOIA.NET intensity")
    cli.add_argument("--romance-intensity", choices=PRESETS, help="set the HOT//PLUG tone")
    cli.add_argument("--turns", type=int, default=0, metavar="N", help="stop after N completed transmissions")
    return cli


def selected(archive, session):
    if session == "latest":
        sessions = archive.summaries()
        if not sessions:
            raise ValueError("no retained sessions")
        return sessions[0]
    return session


def playback(view, first, records, speed):
    anchor = time.monotonic() - first["started"] / speed
    if view.interactive:
        view.seek(first["turn"] - 1)
    for record in itertools.chain((first,), records):
        view.wait(max(0, anchor + record["started"] / speed - time.monotonic()))
        if record.get("spectrum") or record.get("dungeon") or record.get("irc"):
            view.commit(record)
            continue
        role = record["role"]
        view.begin(role, record.get("label", record["theme"][role]), record["cue"], record)
        text = clean(record["text"])
        wpm = (record.get("phase") or {}).get("wpm", 0)
        if view.interactive and wpm:
            view.interval = 0
            reveal_morse(view, text, wpm, speed)
        else:
            view.target(text)
            view.drain()
        view.commit(record)
    view.cancel("END OF TAPE", "")
    view.wait(1.25 / speed)


def stop(_signum, _frame):
    raise KeyboardInterrupt


def pick_theme(exclude=None, offline=False):
    candidates = [load_theme(name) for name in sorted(theme_paths()) if name != exclude]
    themes = [theme for theme in candidates if theme.weight and (not offline or theme.backend_policy != "required")]
    if not themes:
        raise ValueError("no other environments have a positive rotation weight")
    return random.choices(themes, weights=[theme.weight for theme in themes], k=1)[0]


def run_session(theme, settings, archive, session, retained, args):
    last = retained[-1] if retained else None
    station = load_station() if theme.performance == "novograd" else None
    mirror = load_network(args.intensity) if theme.performance == "paranoia" else None
    irc = load_culture() if theme.performance == "irc-channel" else None
    private_line = load_line() if theme.performance == "romance-link" else None
    backend = None
    if theme.backend_policy == "required":
        backend = Ollama(settings)
        backend.require_windows_server()
    elif theme.backend_policy == "optional" and settings.model_assist:
        try:
            candidate = Ollama(settings)
            candidate.require_windows_server()
            backend = candidate
        except (ValueError, ServerUnavailable) as error:
            if args.debug:
                print(f"neuralrot: {inline(str(error))}", file=sys.stderr, flush=True)
    dwell = (theme.dwell_seconds or settings.rotation_seconds) if settings.rotation_seconds else float("inf")
    deadline = time.monotonic() + dwell
    archived_model = settings.model if backend else "procedural"

    def run(view):
        if view.interactive and retained:
            view.seek(retained[0]["turn"] - 1)
            for record in retained:
                view.commit(record)
        elif not view.interactive and (args.debug or theme.presentation != "office-ledger" and theme.performance not in ("morse", "equations", "cats", "lost-adventure", "romance-link", "irc-channel", "linux-shell", "artpack")):
            details = f" / {archived_model}" if args.debug else ""
            print(f"NEURALROT.EXE {inline(theme.name)} / {session}{details}", file=sys.stderr, flush=True)
        if theme.performance == "spectrum":
            return spectrum_live(theme, settings, archive, view, session, args.turns, last, deadline)
        if theme.performance == "artpack":
            return artpack_live(theme, settings, backend, archive, view, session, args.turns, retained, deadline)
        if theme.performance == "dream-adventure":
            return quest_live(theme, settings, backend, archive, view, session, args.turns, retained, deadline)
        if theme.performance == "lost-adventure":
            return dungeon_live(theme, settings, backend, archive, view, session, args.turns, retained, deadline)
        if theme.performance == "linux-shell":
            return shell_live(theme, settings, backend, archive, view, session, args.turns, retained, deadline)
        if irc:
            return irc_live(theme, settings, backend, archive, view, session, args.turns, retained, deadline, irc)
        if private_line:
            return romance_live(theme, settings, backend, archive, view, session, args.turns, retained, deadline,
                                private_line, args.romance_intensity)
        if station:
            return novograd_live(theme, settings, backend, archive, view, session, args.turns, retained, deadline, station)
        if mirror:
            return paranoia_live(theme, settings, backend, archive, view, session, args.turns, retained, deadline, mirror)
        if theme.backend_policy != "required":
            return procedural_live(theme, settings, backend, archive, view, session, args.turns, last, deadline)
        dialogue = Dialogue(theme, settings)
        for record in retained:
            dialogue.accept(record)
        if dialogue.world and last and last.get("world"):
            dialogue.world.restore(last["world"])
        dialogue.rot.restore(retained)
        return live(backend, dialogue, archive, view, session, args.turns, deadline)

    try:
        with_terminal(settings, theme.snapshot(), session, archived_model, settings.mode, run,
                      headless=args.headless, offset=last["elapsed"] if last else 0, debug=args.debug)
    finally:
        if backend:
            backend.close()


def main():
    if WINDOWS:
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8")
    cli = parser()
    args = cli.parse_args()
    if args.turns < 0 or not 0.01 <= args.speed <= 1000:
        cli.error("--turns must be nonnegative and --speed must be between 0.01 and 1000")
    if args.resume and (args.replay or args.pull or args.list_themes or args.list_sessions or args.config or args.diagnostics):
        cli.error("--resume requires a live mode")
    if args.random_theme and (args.theme or args.resume or args.replay or args.pull or args.diagnostics
                              or args.list_themes or args.list_sessions or args.config):
        cli.error("--random-theme requires a new live session without --theme")
    for signum in (signal.SIGTERM, getattr(signal, "SIGHUP", None)):
        if signum is not None:
            signal.signal(signum, stop)
    try:
        if args.config:
            print(CONFIG)
            print("Example:", ROOT / "config.example.toml")
            print("Procedural and rotation example:", ROOT / "config.channel-pack.toml")
            return 0
        if args.list_themes:
            for name in sorted(theme_paths()):
                print(f"{name:12} {inline(load_theme(name).line)}")
            return 0
        overrides = {"theme": args.theme, "model": args.model, "mode": args.mode, "threads": args.threads,
                     "surrealism": args.surrealism, "procedural": False if args.no_art else None,
                     "rotation_seconds": args.rotate, "model_assist": True if args.model_assist else None}
        settings = load_settings(args.settings, **overrides)
        if args.pull:
            if not WINDOWS:
                settings.endpoint = ""
            Ollama(settings).pull()
            return 0
        archive = Archive(args.state_dir, settings)
        if args.list_sessions:
            for session in archive.summaries():
                print(session)
            return 0
        if args.diagnostics:
            session = selected(archive, args.diagnostics)
            found = False
            for record in archive.records(session):
                found = True
                if record.get("rot") or record.get("diagnostics"):
                    detail = {key: record.get(key) for key in ("id", "turn", "model", "rot", "rot_state",
                                                               "rot_attempts", "diagnostics", "metrics")}
                    counts = record.get("diagnostics")
                    if record.get("office") and isinstance(counts, dict) and "office regeneration attempts" in counts:
                        detail["accepted"] = record["text"]
                        if "office_attempts" in record:
                            detail["office_attempts"] = record["office_attempts"]
                    print(json.dumps(detail, ensure_ascii=True))
            if not found:
                raise ValueError(f"no retained transmissions for {session}")
            return 0
        if args.replay:
            session = selected(archive, args.replay)
            with closing(archive.records(session)) as records:
                first = next(records, None)
                if first is None:
                    raise ValueError(f"no retained transmissions for {session}")
                presentation = first.get("presentation") or {}
                replay = replace(settings, typing_ms=presentation.get("typing_ms", settings.typing_ms),
                                 glitch_chance=presentation.get("glitch_chance", settings.glitch_chance))
                with_terminal(replay, first["theme"], session, first["model"], "replay",
                              lambda view: playback(view, first, records, args.speed),
                              headless=args.headless, speed=args.speed, offset=first["started"],
                              observe=presentation.get("observe", False), debug=args.debug)
            return 0
        if settings.rotation_seconds and args.turns:
            cli.error("--turns requires a single session; use --rotate 0 to disable rotation")
        with archive.writer():
            resume = args.resume
            if resume is None and not args.random_theme and settings.auto_resume and archive.summaries():
                resume = "latest"
            session = selected(archive, resume) if resume else new_id()
            retained = deque(archive.records(session),
                             maxlen=max(16, settings.history_pairs * 3 + 4)) if resume else []
            if resume:
                if not retained:
                    raise ValueError(f"no retained transmissions for {session}")
                last = retained[-1]
                if args.theme and args.theme != last["theme"]["id"]:
                    raise ValueError("resume requires the original theme")
                overrides["theme"] = last["theme"]["id"]
                if last["model"] != "procedural":
                    overrides["model"] = args.model or last["model"]
            if WINDOWS and (args.random_theme or settings.rotation_seconds):
                offline = not Ollama(settings).available()
            else:
                offline = not (settings.endpoint or shutil.which("ollama"))
            if args.random_theme:
                theme = pick_theme(offline=offline)
            else:
                theme = load_theme(overrides["theme"] or settings.theme)
            scene_key = {"lost-adventure": "dungeon", "romance-link": "romance", "irc-channel": "irc",
                         "linux-shell": "linux_shell"}.get(theme.performance)
            if theme.presentation == "office-ledger":
                scene_key = "office"
            legacy = (retained and theme.performance in ("dream-adventure", "artpack")
                      and retained[-1]["theme"].get("performance") != theme.performance)
            if legacy or (retained and scene_key and not retained[-1].get(scene_key)):
                if args.debug:
                    print(f"{theme.name}: starting a new session from the legacy recording", file=sys.stderr)
                session, retained = new_id(), []
            while True:
                settings = load_settings(args.settings, theme_defaults=theme.sampling,
                                         **(overrides | {"theme": theme.id}))
                try:
                    run_session(theme, settings, archive, session, retained, args)
                except (ModelMissing, ServerUnavailable):
                    if not settings.rotation_seconds:
                        raise
                    offline = True
                if not settings.rotation_seconds:
                    break
                theme = pick_theme(exclude=theme.id, offline=offline)
                session, retained = new_id(), []
                overrides["model"] = args.model
        return 0
    except KeyboardInterrupt:
        return 0
    except (BackendError, OSError, ValueError, curses.error) as error:
        print(f"neuralrot: {inline(str(error))}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
