"""Local inference and recording for the private line."""

import time
from collections import Counter

from .backend import BackendError, ModelMissing
from .engine import read_segment
from .romance import RomanceLink, accepted_text, loop_reason


def romance_live(theme, settings, backend, archive, view, session, turns, retained, deadline, config, preset):
    last = retained[-1] if retained else {}
    link = RomanceLink(config, session, preset, last.get("world"))
    turn = last.get("turn", 0)
    end = turn + turns if turns else float("inf")
    start = time.monotonic() - last.get("elapsed", 0)
    manual = False
    failures = 0
    while turn < end and time.monotonic() < deadline:
        turn += 1
        began = time.monotonic()
        if view.take_fracture():
            manual = True
        retune = ""
        if link.step != 1:
            if settings.rot_enabled and turn - link.last_retune > max(4, settings.rot_cooldown):
                retune = loop_reason(list(link.recent), [profile.name for profile in link.pair], settings.rot_sensitivity)
                if not retune and link.stalls >= 2:
                    retune = "repeated private images"
            retune = link.choose(turn, reason=retune, manual=manual)
            manual = False
        scene = link.scene(turn, settings.procedural)
        diagnostics = Counter()
        if retune:
            diagnostics["retuned: " + retune] += 1
        role = "explorer" if link.step == 0 else "system"
        prompt, text, metrics = "", "", {}
        for attempt in range(2):
            prompt = link.messages(attempt)
            style = getattr(theme, role + "_prompt")
            example = getattr(theme, role + "_example")
            messages = [{"role": "system", "content": f"{style}\n{link.voice()}"}]
            if example:
                messages.extend(({"role": "user", "content": example[0]}, {"role": "assistant", "content": example[1]}))
            messages.append({"role": "user", "content": prompt})
            letter = scene["kind"] == "letter"
            limit = 84 if letter else 58
            try:
                event, value = read_segment(backend, view, messages, link.labels, attempt, token_limit=limit,
                                            role=role, finish_sentences=theme.protects_sentences(role))
            except ModelMissing:
                raise
            except BackendError:
                event, value = "error", ""
            if event == "missing":
                raise ModelMissing(value)
            if event == "error":
                failures += 1
                diagnostics["private line unavailable"] += 1
                if failures % 3 == 0 and backend.private:
                    backend.close()
                break
            failures = 0
            candidate = accepted_text(value, 320 if letter else 235) if event in ("done", "trimmed") else ""
            issue = link.issue(candidate, retune) if candidate else "unfinished or rejected packet"
            if candidate and example and candidate.casefold() == example[1].casefold():
                issue = "sample echo"
            if not issue:
                text, metrics = candidate, backend.stats
                if event == "trimmed" or candidate != " ".join(value.split()):
                    diagnostics["kept complete sentences"] += 1
                break
            diagnostics[issue] += 1
            if issue in ("repeated image", "benchmark or pulse fixation"):
                link.stalls = min(4, link.stalls + 1)
            if time.monotonic() >= deadline:
                return
        generated = bool(text)
        if not generated:
            text = link.fallback()
            diagnostics["authored private message"] += 1
        link.accept(text, generated=generated)
        aired = round(time.monotonic() - start, 3)
        record = {
            "version": 1, "id": session, "turn": turn, "theme": theme.snapshot(), "model": settings.model,
            "role": role, "format": theme.presentation, "cue": "", "romance": scene, "world": link.snapshot(),
            "text": text, "input": prompt, "started": aired, "elapsed": aired,
            "metrics": metrics, "diagnostics": dict(diagnostics),
            "presentation": {"observe": settings.mode == "observe", "typing_ms": settings.typing_ms,
                             "glitch_chance": 0.0},
        }
        label = scene["pair"][scene["speaker"]]
        view.begin(role, label, "", record)
        view.target(text)
        view.drain()
        record["elapsed"] = round(time.monotonic() - start, 3)
        archive.append(record)
        view.commit(record)
        idle = (time.monotonic() - began) * (1 / settings.duty_cycle - 1)
        if failures:
            idle = max(idle, min(30, 2 ** min(5, failures - 1)))
        delay = settings.pause * (1.55 if scene["title"] else 0.8 + link.rng(turn, "pause").random() * 0.5)
        if turn < end:
            view.wait(max(0, min(max(idle, delay), deadline - time.monotonic())))
