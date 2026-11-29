from string import Template

FORMATS = {
    "terminal": "Use console input or output.",
    "radio": "Use a brief broadcast, aircheck, or editorial cut-in.",
    "state-radio": "Read a brief official bulletin or a numbered correction on air.",
    "novograd-radio": "Read one finished Novograd state broadcast.",
    "paranoia-feed": "Transmit a finished item on the fictional pirate feed.",
    "bbs": "Use a terse message-board post, subject line, or file listing.",
    "dialogue": "Speak one thought, question, or objection directly.",
    "intercept": "Transmit a packet, identifier, or fragment of intercepted traffic.",
    "research": "Leave an observation with a coordinate, measurement, or inconsistency.",
    "document": "Produce an excerpt, annotation, or correction to a classified record.",
    "protocol": "Send machine-readable fields, delimiters, or an invalid packet.",
    "anonymous": "Send unattributed fragments or objects.",
    "announcement": "Issue a short public announcement, correction, or notice.",
    "fragments": "Leave fragments, lists, symbols, or unrelated pieces of language.",
    "artpack": "Compose text and symbols as a small piece of artwork.",
    "lost-adventure": "Record one command and its resolved scene.",
    "adventure": "Use an adventure command or a short room description.",
    "office": "Write one internal office message.",
    "office-ledger": "Write one message in a Ninefold Systems thread.",
    "romance-link": "Send one private message on the direct line.",
    "private": "Write one private network message.",
    "irc-channel": "Send a single line to the local channel.",
    "irc": "Write one short IRC message.",
    "linux-shell": "Show a Bash command and its simulated output.",
    "shell": "Write one fictional console entry.",
}
METRICS = {"clock", "count", "integrity", "sector", "reality", "node", "hex"}


def heading(style, role, name, number):
    if style in ("anonymous", "fragments", "lost-adventure", "artpack"):
        return ""
    if style in ("adventure", "shell"):
        return (">" if style == "adventure" else "r00t@toy:~$") if role == "explorer" else ""
    if style in ("office", "office-ledger", "private", "irc"):
        hour, minute = divmod((3 * 60 + 14 + number // 2) % 1440, 60)
        if style == "irc":
            return f"[{hour:02d}:{minute:02d}] <{name}>"
        if style in ("office", "office-ledger"):
            return f"[{hour:02d}:{minute:02d}] {name}  /  MSG {number:04d}"
        return f"[{number:04X}] ◆ {name}"
    if style == "dialogue":
        return f"{name} ·"
    if style == "radio":
        return f"{'STUDIO' if role == 'explorer' else 'CUT-IN'} / {name} ──"
    if style == "state-radio":
        register = "BULLETIN" if role == "explorer" else "CORRECTION"
        return f"★ FILE DS-{number:05d} / {register} / {name}"
    if style == "bbs":
        return f"MSG #{number:04d}   FROM/{name}"
    if style == "research":
        return f"LOG {number:04d} / {name}"
    if style == "document":
        return f"FILE {number:04X}    {name}    [RESTRICTED]"
    if style == "announcement":
        return f"·· PA/{number:04d} ·· {name}"
    if style == "intercept":
        return f"[{number:04X}H]  CARRIER/{name}"
    if style == "protocol":
        return f":: {number:04X} / {name}"
    marker = ">>" if role == "explorer" else "<<"
    return f"{marker} {number:06X}  {name}"


def transmission(style, role, name, number, text):
    title = heading(style, role, name, number)
    if style == "irc" and text.startswith("/me "):
        return "", f"{title.split(' <', 1)[0]} * {name} {text[4:]}"
    if title and style in ("irc", "adventure", "shell"):
        return "", f"{title} {text}"
    return title, text


def telemetry(template, count, clock, node, decay):
    return Template(template).safe_substitute(
        clock=clock, count=f"{count:05d}", hex=f"{count:04X}", node=node,
        sector=f"{(count * 13 + 83) % 4096:03X}",
        integrity=f"{max(11, 97 - decay * 13 - count % 7):02d}%",
        reality=f"{max(0.09, 0.99 - decay * 0.19 - (count % 7) * 0.01):.2f}",
    )
