"""Local inference and recording for the private line."""

import time
from collections import Counter

from .backend import BackendError, ModelMissing
from .engine import read_segment
from .romance import RomanceLink, loop_reason


def romance_live(theme, settings, backend, archive, view, session, turns, retained, deadline, config, preset):
    last = retained[-1] if retained else {}
    link = RomanceLink(config, session, preset, retained)
    turn = last.get("turn", 0)
    end = turn + turns if turns else float("inf")
    start = time.monotonic() - last.get("elapsed", 0)
    failures = 0
    while turn < end and time.monotonic() < deadline:
        turn += 1
        diagnostics = Counter()
        manual = view.take_fracture()
        reason = ""
        if settings.rot_enabled and turn - link.last_retune > settings.rot_cooldown:
            recent = [text for _, text in link.recent][-(turn - link.last_retune):]
            reason = loop_reason(recent, link.labels, settings.rot_sensitivity)
        retune = link.choose(turn, reason, manual)
        attempt = 0
        role = "explorer" if link.speaker == 0 else "system"
        style = getattr(theme, role + "_prompt")
        while True:
            if time.monotonic() >= deadline:
                return
            if view.take_fracture():
                retune = link.choose(turn, manual=True)
            messages = link.messages(turn, style, settings, retune=retune)
            began = time.monotonic()
            try:
                event, raw = read_segment(backend, view, messages, link.labels, attempt, role=role,
                                          finish_sentences=theme.protects_sentences(role))
            except ModelMissing:
                raise
            except (BackendError, OSError) as error:
                event, raw = "error", str(error)
            if event == "missing":
                raise ModelMissing(raw)
            idle = (time.monotonic() - began) * (1 / settings.duty_cycle - 1)
            if event == "error":
                failures += 1
                issue = "private line unavailable"
                delay = min(30, 2 ** min(5, failures - 1))
                if failures % 3 == 0 and backend.private:
                    backend.close()
            else:
                failures = 0
                text, issue = ("", raw) if event == "rejected" else link.reply(raw)
                if not issue:
                    if event == "trimmed":
                        diagnostics["kept complete sentences"] += 1
                    break
                delay = min(12, 0.7 * (attempt + 1))
            diagnostics[issue] += 1
            attempt += 1
            if (settings.rot_enabled and attempt >= 2 and not retune and event != "error"
                    and turn - link.last_retune > settings.rot_cooldown):
                reason = "repeated private drafts" if issue == "repeated private message" else "rejected private drafts"
                retune = link.choose(turn, reason)
            detail = f"regeneration attempt {attempt + 1}"
            if event == "error" and raw:
                detail += f" / {raw[:160]}"
            view.cancel(issue.upper(), detail)
            view.wait(max(0, min(max(idle, delay), deadline - time.monotonic())))

        diagnostics["model private message"] = 1
        diagnostics["private regeneration attempts"] = attempt
        diagnostics["regenerated private message"] = int(attempt > 0)
        diagnostics["authored private message"] = 0
        if retune:
            diagnostics["retuned: " + retune] += 1
        scene = link.scene(turn, settings.procedural)
        link.accept(text, turn)
        aired = round(time.monotonic() - start, 3)
        record = {
            "version": 1, "id": session, "turn": turn, "theme": theme.snapshot(), "model": settings.model,
            "role": role, "format": theme.presentation, "cue": "", "romance": scene, "world": link.snapshot(),
            "text": text, "input": messages[0]["content"] + ("\n\n" + messages[-1]["content"] if len(messages) > 1 else ""),
            "started": aired, "elapsed": aired, "metrics": backend.stats, "diagnostics": dict(diagnostics),
            "presentation": {"observe": settings.mode == "observe", "typing_ms": settings.typing_ms,
                             "glitch_chance": 0.0},
        }
        view.begin(role, scene["pair"][scene["speaker"]], "", record)
        view.target(text)
        view.drain()
        record["elapsed"] = round(time.monotonic() - start, 3)
        archive.append(record)
        view.commit(record)
        if turn < end:
            delay = settings.pause * (1.55 if scene["title"] else 0.8 + link.rng(turn, "pause").random() * 0.5)
            view.wait(max(0, min(max(idle, delay), deadline - time.monotonic())))
