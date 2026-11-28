import argparse
import curses
import itertools
import signal
import sys
import time
from collections import deque
from contextlib import closing
from dataclasses import replace
from pathlib import Path

from .backend import BackendError, Ollama
from .display import with_terminal
from .engine import Dialogue, live
from .settings import CONFIG, ROOT, STATE, load_settings, load_theme, theme_paths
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
    mode.add_argument("--config", action="store_true", help="print the user config path and bundled example")
    mode.add_argument("--pull", action="store_true", help="download --model into the private Ollama cache")
    cli.add_argument("--settings", type=Path, help="read this TOML config instead of the user config")
    cli.add_argument("--theme", help="use a built-in or user theme ID")
    cli.add_argument("--model", help="use this locally installed Ollama model")
    cli.add_argument("--threads", type=int, help="number of CPU inference threads")
    cli.add_argument("--resume", metavar="SESSION", help="continue a session ID or 'latest'")
    cli.add_argument("--speed", type=float, default=1.0, help="replay speed multiplier (default 1)")
    cli.add_argument("--state-dir", type=Path, default=STATE, help="override transcript location")
    cli.add_argument("--headless", action="store_true", help="print dialogue to stdout")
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
        role = record["role"]
        view.begin(role, record["theme"][role], record["cue"])
        view.target(clean(record["text"]))
        view.drain()
        view.commit(record)
    view.cancel("END OF TAPE", "")
    view.wait(1.25 / speed)


def stop(_signum, _frame):
    raise KeyboardInterrupt


def main():
    cli = parser()
    args = cli.parse_args()
    if args.turns < 0 or not 0.01 <= args.speed <= 1000:
        cli.error("--turns must be nonnegative and --speed must be between 0.01 and 1000")
    if args.resume and (args.replay or args.pull or args.list_themes or args.list_sessions or args.config):
        cli.error("--resume requires a live mode")
    for signum in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, stop)
    try:
        if args.config:
            print(CONFIG)
            print("Example:", ROOT / "config.example.toml")
            return 0
        if args.list_themes:
            for name in sorted(theme_paths()):
                print(f"{name:12} {inline(load_theme(name).line)}")
            return 0
        settings = load_settings(args.settings, theme=args.theme, model=args.model, mode=args.mode, threads=args.threads)
        if args.pull:
            settings.endpoint = ""
            Ollama(settings).pull()
            return 0
        archive = Archive(args.state_dir, settings)
        if args.list_sessions:
            for session in archive.summaries():
                print(session)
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
                              observe=presentation.get("observe", False))
            return 0
        with archive.writer():
            resume = args.resume
            if resume is None and settings.auto_resume and archive.summaries():
                resume = "latest"
            session = selected(archive, resume) if resume else new_id()
            retained = deque(archive.records(session), maxlen=max(12, settings.history_pairs * 2 + 2)) if resume else []
            if resume:
                if not retained:
                    raise ValueError(f"no retained transmissions for {session}")
                last = retained[-1]
                if args.theme and args.theme != last["theme"]["id"]:
                    raise ValueError("resume requires the original theme")
                settings.theme = last["theme"]["id"]
                settings.model = args.model or last["model"]
                settings.validate()
            theme = load_theme(settings.theme)
            dialogue = Dialogue(theme, settings)
            for record in retained:
                dialogue.accept(record)
            backend = Ollama(settings)

            def run(view):
                if view.interactive:
                    if retained:
                        view.seek(retained[0]["turn"] - 1)
                    for record in retained:
                        view.commit(record)
                else:
                    print(f"NEURALROT.EXE {inline(theme.name)} / {session} / {settings.model}", file=sys.stderr, flush=True)
                live(backend, dialogue, archive, view, session, args.turns)

            try:
                with_terminal(settings, theme.snapshot(), session, settings.model, settings.mode, run,
                              headless=args.headless, offset=dialogue.elapsed)
            finally:
                backend.close()
        return 0
    except KeyboardInterrupt:
        return 0
    except (BackendError, OSError, ValueError, curses.error) as error:
        print(f"neuralrot: {inline(str(error))}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
