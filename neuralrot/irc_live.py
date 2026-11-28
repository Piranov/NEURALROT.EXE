"""Drive the fictional channel with one shared local model."""

import time
from collections import Counter

from .backend import BackendError, ModelMissing
from .engine import read_segment
from .irc_channel import Channel, Line, critique


def irc_live(theme, settings, backend, archive, view, session, turns, retained, deadline, culture):
    last = retained[-1] if retained else {}
    channel = Channel(culture, session, last.get("world"))
    turn = last.get("turn", 0)
    start = time.monotonic() - last.get("elapsed", 0)
    end = turn + turns if turns else float("inf")
    failures = 0
    manual = False
    while turn < end and time.monotonic() < deadline:
        began = time.monotonic()
        turn += 1
        manual |= view.take_fracture()
        previous = channel.current
        automatic = settings.rot_enabled and channel.pressure >= 3 and channel.beat >= 9
        planned = channel.next(turn, manual=manual, retune=automatic)
        diagnostics = Counter()
        prompt, metrics = "", {}
        if previous and channel.current != previous:
            if manual or automatic:
                diagnostics["new argument: " + ("manual" if manual else "rejected or repetitive lines")] += 1
            manual = False
        if isinstance(planned, Line):
            actor = culture.people[planned.actor]
            role = "explorer" if planned.actor == channel.lead else "system"
            prompt = planned.brief
            example = planned.example
            peer = channel.rival if planned.actor == channel.lead else channel.lead
            labels = channel.nicks[peer], channel.nicks[planned.actor]
            style = getattr(theme, role + "_prompt")
            messages = [{"role": "system", "content": f"{style}\nYour typing: {actor.voice}. Preference: {actor.bias}."},
                        {"role": "user", "content": example[0]},
                        {"role": "assistant", "content": example[1].removeprefix("reply: ")},
                        {"role": "user", "content": prompt}]
            if time.monotonic() >= deadline:
                return
            budget = {"short": 30, "line": 40, "rant": 52}[planned.band]
            try:
                event, value = read_segment(backend, view, messages, labels, 0, token_limit=budget,
                                            role=role, finish_sentences=False)
            except ModelMissing:
                raise
            except BackendError:
                event, value = "error", ""
            if event == "missing":
                raise ModelMissing(value)
            if event == "error":
                failures += 1
                if failures % 3 == 0 and backend.private:
                    backend.close()
            else:
                failures = 0
            text, issue = "", "inference unavailable" if event == "error" else "invalid generation"
            if event == "done":
                recent = [text.casefold() for _, text in channel.history]
                text, issue = critique(value, planned.band, backend.output_limited, planned.grounding, recent, example)
            if issue:
                diagnostics[issue] += 1
                diagnostics["channel copy"] += 1
                channel.pressure = min(8, channel.pressure + 1)
                text = planned.fallback
            else:
                diagnostics["model line"] += 1
                metrics = backend.stats
                if text != " ".join(value.split()):
                    diagnostics["kept complete unit"] += 1
                channel.pressure = max(0, channel.pressure - 1)
            packet = channel.chat(planned.actor, channel.style(text, planned.actor, channel.rng(turn, "style")))
        else:
            role = "system"
            packet = planned
        scene = channel.scene(packet, turn)
        aired = round(time.monotonic() - start, 3)
        record = {
            "version": 1, "id": session, "turn": turn, "theme": theme.snapshot(), "model": settings.model,
            "role": role, "format": theme.presentation, "cue": "", "text": scene["body"], "input": prompt,
            "started": aired, "elapsed": aired, "irc": scene, "world": channel.snapshot(),
            "metrics": metrics, "diagnostics": dict(diagnostics),
            "presentation": {"observe": settings.mode == "observe", "typing_ms": 0, "glitch_chance": 0.0},
        }
        archive.append(record)
        view.commit(record)
        if turn < end:
            delay = settings.pause * (0.38 if channel.flood[0] else 0.62 + channel.rng(turn, "pace").random())
            idle = (time.monotonic() - began) * (1 / settings.duty_cycle - 1)
            if failures:
                idle = max(idle, min(20, 2 ** min(5, failures - 1)))
            view.wait(max(0, min(max(delay, idle), deadline - time.monotonic())))
