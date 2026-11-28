"""Live parser loop. The model proposes input and can select established room prose."""

import random
import time
from collections import Counter

from .backend import BackendError, ModelMissing
from .dungeon import Dungeon, atmosphere
from .engine import read_segment

COMMAND_BUDGET = 18
PLAYER = ("ROOM", "PLAYER")


def read_command(backend, view, theme, situation):
    messages = [{"role": "system", "content": theme.explorer_prompt}, {"role": "user", "content": situation}]
    return read_segment(backend, view, messages, PLAYER, 0, token_limit=COMMAND_BUDGET,
                        role="explorer", finish_sentences=False)


def read_atmosphere(backend, view, theme, result, room):
    messages = [
        {"role": "system", "content": theme.system_prompt},
        {"role": "user", "content": f"{room}\nChoose one line:\n" + "\n".join(result.air)},
    ]
    event, value = read_segment(backend, view, messages, ("ROOM", "PARSER"), 0, token_limit=28,
                                finish_sentences=theme.protects_sentences("system"))
    if event == "missing":
        raise ModelMissing(value)
    if event in ("done", "trimmed"):
        return atmosphere(value, result.air)
    return ""


def dungeon_live(theme, settings, backend, archive, view, session, turns, retained, deadline):
    last = retained[-1] if retained else {}
    dungeon = Dungeon(session, last.get("world"))
    turn = last.get("turn", 0)
    start = time.monotonic() - last.get("elapsed", 0)
    end = turn + turns if turns else float("inf")
    opening = not last.get("dungeon")
    failures = 0
    while turn < end and time.monotonic() < deadline:
        began = time.monotonic()
        diagnostic, metrics = Counter(), {}
        prompt, delay = "", settings.pause
        if opening or dungeon.ending:
            if not opening:
                dungeon.restart(dungeon.chapter + 1)
            text, opening = dungeon.opening(), False
        else:
            manual = view.take_fracture()
            reason = dungeon.loop() if settings.rot_enabled else ""
            cooldown = max(4, settings.rot_cooldown)
            retune = manual or (reason and dungeon.moves - dungeon.last_hint >= cooldown)
            suggestions = dungeon.suggestions()
            reconsider = dungeon.reconsider(suggestions) if retune else ""
            prompt = dungeon.situation(suggestions, reconsider)
            if retune:
                diagnostic["reconsidered: " + ("manual" if manual else reason)] += 1
                dungeon.last_hint = dungeon.moves + 1
            try:
                event, response = read_command(backend, view, theme, prompt)
            except ModelMissing:
                raise
            except BackendError:
                event, response = "error", ""
            if event == "missing":
                raise ModelMissing(response)
            command = ""
            if event == "done":
                command = dungeon.player_command(response, suggestions)
            if event == "error":
                failures += 1
                if backend.private and failures % 3 == 0:
                    backend.close()
                diagnostic["player unavailable"] += 1
            else:
                failures = 0
            if command and (retune or reason) and command != suggestions[0]:
                command = ""
            if command:
                metrics = backend.stats
                diagnostic["model command"] += 1
            else:
                command = suggestions[0]
                diagnostic["parser fallback"] += 1
            result = dungeon.resolve(command)
            text = result.text
            if result.air and not failures and time.monotonic() < deadline:
                try:
                    line = read_atmosphere(backend, view, theme, result, dungeon.tape.rooms[dungeon.room].title)
                except ModelMissing:
                    raise
                except BackendError:
                    line = ""
                if not line:
                    diagnostic["authored room prose"] += 1
                    line = random.Random(f"{dungeon.seed}:{dungeon.chapter}:{dungeon.room}").choice(result.air)
                else:
                    diagnostic["selected room prose"] += 1
                text += "\n\n" + line
            text = f"> {command.upper()}\n\n{text}"
            if reconsider:
                text = reconsider + "\n\n" + text
            pace = random.Random(f"{dungeon.seed}/{dungeon.chapter}/{dungeon.moves}/pace").uniform(0.68, 1.42)
            delay *= pace * (1.8 if len(result.text) > 140 else 1)
            delay = max(delay, (time.monotonic() - began) * (1 / settings.duty_cycle - 1))
            if failures:
                delay = max(delay, min(30, 2 ** min(5, failures - 1)))
            if dungeon.ending:
                delay = max(delay, 4 * settings.pause)
        turn += 1
        aired = round(time.monotonic() - start, 3)
        record = {
            "version": 1, "id": session, "turn": turn, "theme": theme.snapshot(), "model": settings.model,
            "role": "system", "format": theme.presentation, "cue": "", "text": text, "input": prompt,
            "started": aired, "elapsed": aired, "dungeon": dungeon.context_status(), "world": dungeon.snapshot(),
            "metrics": metrics, "diagnostics": dict(diagnostic),
            "presentation": {"observe": settings.mode == "observe", "typing_ms": 0, "glitch_chance": 0.0},
        }
        archive.append(record)
        view.commit(record)
        if turn < end:
            view.wait(max(0, min(delay, deadline - time.monotonic())))
