from string import Template

FORMATS = {
    "terminal": "Use console input or output.",
    "radio": "Use a brief broadcast, aircheck, or editorial cut-in.",
    "bbs": "Use a terse message-board post, subject line, or file listing.",
    "dialogue": "Speak one thought, question, or objection directly.",
    "intercept": "Transmit a packet, identifier, or fragment of intercepted traffic.",
    "research": "Leave an observation with a coordinate, measurement, or inconsistency.",
    "document": "Produce an excerpt, annotation, or correction to a classified record.",
    "protocol": "Send machine-readable fields, delimiters, or an invalid packet.",
    "anonymous": "Send unattributed fragments or objects.",
    "announcement": "Issue a short public announcement, correction, or notice.",
    "fragments": "Leave fragments, lists, symbols, or unrelated pieces of language.",
}
METRICS = {"clock", "count", "integrity", "sector", "reality", "node", "hex"}


def heading(style, role, name, number):
    if style in ("anonymous", "fragments"):
        return ""
    if style == "dialogue":
        return f"{name} ·"
    if style == "radio":
        return f"{'STUDIO' if role == 'explorer' else 'CUT-IN'} / {name} ──"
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


def telemetry(template, count, clock, node, decay):
    return Template(template).safe_substitute(
        clock=clock, count=f"{count:05d}", hex=f"{count:04X}", node=node,
        sector=f"{(count * 13 + 83) % 4096:03X}",
        integrity=f"{max(11, 97 - decay * 13 - count % 7):02d}%",
        reality=f"{max(0.09, 0.99 - decay * 0.19 - (count % 7) * 0.01):.2f}",
    )
