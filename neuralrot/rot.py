"""Bounded, local detection of dialogue habits and repeated scene structure."""
import random
import re
from collections import deque

from .text import inline

WORDS = re.compile(r"[^\W_]+", re.UNICODE)
NUMBER = re.compile(r"\d+")
CLAUSE = re.compile(r"(?<=[!?;.])\s+|\n+")
SOCIAL = {
    "apology": r"sorry|apologiz(?:e|ed)|apologies|my mistake|my fault",
    "gratitude": r"thank(?:s|ful| you)?|grateful|gratitude|appreciat(?:e|ed|ion)|owe you one|much obliged|cheers",
    "praise": r"you(?: re| are) (?:right|great|amazing|wonderful|incredible|brilliant|the best)|well (?:done|said)|great (?:work|job)|brilliant(?:ly)?|excellent(?: work)?|impress(?:ive|ed)|admire|kudos|you (?:pose|raise) (?:an? )?(?:interesting|good|intriguing) (?:point|questions?)",
    "encouragement": r"keep (?:going|coding|it up|up the|doing)|stay (?:strong|safe|positive|curious)|you(?: ve got| can do| got) this|good luck|believe in you|hang in there|don t give up",
    "greeting": r"hello|hi|good (?:morning|evening|afternoon)|greetings|welcome back|nice to meet",
    "farewell": r"goodbye|farewell|see you|take care|until next time|signing off|best regards|have a (?:good|great|nice|wonderful|fantastic|lovely) (?:day|night|weekend|time)|all the best",
    "agreement": r"i (?:fully |completely |totally )?agree|i concur|i m with you|i see it the same way|you(?: re| are) (?:right|absolutely right)|indeed|absolutely|exactly|of course|undoubtedly|sounds right|well said|that(?: s| is) (?:true|correct|right)|same here",
    "assistant": r"happy to help|glad (?:i could help|to help|to assist)|how (?:may|can) i (?:assist|help)|feel free to (?:ask|reach out)|if you (?:have any|need any)|anything else|here to (?:help|assist|support)|let me know|as an ai|provide (?:more context|further details)|how (?:can|may) i assist|what s on your mind|reflecting on your words|follow up on your request",
}
SOCIAL = {key: re.compile(rf"\b(?:{pattern})\b") for key, pattern in SOCIAL.items()}
STOP = set("""a an the of to in on for and or but with that this by at from as it is be was are were
my your you i me we our they them their has had have can will would should could not so if about when
all just very more some only here there than what which who how been do did us its really many
good great wonderful appreciate helping help thanks thank glad enjoyed enjoy well said wish hope
next day time strong absolutely right much same both again continue regards said any else""".split())
OBJECT = re.compile(r"(?:\b\d[\d:.-]*\b|[A-Za-z0-9_-]+\.(?:nfo|exe|rom|dat|wav|bin|log|zip|img)\b|(?:/\w+){2,}|\b[A-Z]{2,}-\d+\b)", re.I)


def normalize(value):
    return " ".join(WORDS.findall(value.casefold()))


def signature(value):
    return NUMBER.sub("#", normalize(value))


def shingles(words):
    return set(zip(words, words[1:], words[2:]))


def overlap(left, right):
    return len(left & right) / len(left | right) if left or right else 0.0


def objects(text, ignore=()):
    result = set()
    for clause in CLAUSE.split(text):
        items = OBJECT.findall(clause)
        if not items:
            continue
        key = normalize(clause)
        if any(name not in ignore and pattern.search(key) for name, pattern in SOCIAL.items()):
            continue
        distinct = {word for word in key.split() if len(word) > 2 and word not in STOP and not word.isdigit()}
        result.update(item.casefold() for item in items if not item[0].isdigit() or len(distinct) >= 3)
    return result


def assess(texts, names, sensitivity, ignore=()):
    """Return evidence only when patterns recur across multiple transmissions."""
    if len(texts) < 4:
        return ()
    keys = [normalize(text) for text in texts]
    content = [set(word for word in key.split() if len(word) > 2 and word not in STOP) for key in keys]
    social = [{name for name, pattern in SOCIAL.items() if name not in ignore and pattern.search(key)} for key in keys]
    n = len(texts)
    novelty = []
    seen = set()
    for words in content:
        novelty.append(len(words - seen) / max(1, len(words)))
        seen.update(words)
    motifs = [objects(text, ignore) for text in texts]
    grounding = sum(bool(items - set().union(*motifs[:index])) for index, items in enumerate(motifs))
    recent = min(n, max(3, n // 2 + 1 + int(sensitivity < 0.35) - int(sensitivity > 0.8)))
    reasons = []
    recurring = {key for key in SOCIAL if sum(key in tags for tags in social) >= 2}
    # A greeting attached to a new data field is valid radio or BBS etiquette.
    if recurring and sum(bool(tags) for tags in social) >= recent and grounding <= n // 3:
        reasons.append("social:" + ",".join(sorted(recurring)))
    if sum("assistant" in tags for tags in social) >= 2 and grounding <= n // 3:
        reasons.append("assistant-register")
    structures = [shingles(signature(text).split()) for text in texts]
    threshold = 0.76 - 0.21 * sensitivity
    similar = sum(any(overlap(terms, old) >= threshold for old in structures[:i])
                  for i, terms in enumerate(structures) if len(terms) >= 3)
    openings = [" ".join(signature(key).split()[:4]) for key in keys if len(key.split()) >= 6]
    topical = sum(any(overlap(terms, old) >= 0.26 for old in content[:i])
                  for i, terms in enumerate(content) if len(terms) >= 3)
    template_loop = similar >= max(2, n // 2 - int(sensitivity > 0.65)) and grounding <= n // 2
    opener_loop = len(openings) - len(set(openings)) >= 2 and topical >= 2 and grounding <= n // 3
    if template_loop or opener_loop:
        reasons.append("repeated-structure")
    low_novelty = sum(value <= (0.24 + 0.22 * sensitivity) for value in novelty[1:]) >= recent - 1
    if grounding <= 1 and low_novelty and topical >= 2:
        reasons.append("stalled-topic")
    for name in set(map(normalize, names)) - {""}:
        mentions = sum(len(re.findall(rf"(?<!\w){re.escape(name)}(?!\w)", key)) for key in keys)
        if mentions >= n + 1 and grounding <= 1 and (reasons or sum(novelty[1:]) / (n - 1) < 0.45):
            reasons.append("name-fixation")
            break
    return tuple(reasons)


class RotEngine:
    def __init__(self, theme, settings, rng=None):
        self.theme, self.settings = theme, settings
        self.rng = rng or random.Random()
        self.recent = deque(maxlen=settings.rot_window)
        self.stage = self.until = self.healthy = 0

    def restore(self, records):
        for record in records:
            plan = record.get("rot")
            self.accept(record.get("rot_text", record["text"]), record["turn"], plan)
            state = record.get("rot_state")
            if isinstance(state, dict):
                self.stage, self.until, self.healthy = (state["stage"], state["until"], state["healthy"])

    def evidence(self):
        pressure = min(1, self.settings.rot_sensitivity * self.theme.rot.get("pressure", 1.0))
        return assess(list(self.recent), (self.theme.explorer, self.theme.system), pressure,
                      self.theme.rot.get("ignore_social", ()))

    def state(self):
        return {"stage": self.stage, "until": self.until, "healthy": self.healthy}

    def accept(self, value, turn, plan):
        if plan:
            self.stage = plan["stage"]
            self.until = turn + self.settings.rot_cooldown + self.theme.rot.get("cooldown", 0)
            self.healthy = 0
            if self.stage == 4:
                self.recent.clear()
        self.recent.append(value)
        if not plan:
            self.healthy = 0 if self.evidence() else min(24, self.healthy + 1)
            if self.healthy >= max(3, self.settings.rot_window - 1):
                self.stage = max(0, self.stage - 1)
                self.healthy = 0

    def plan(self, turn, *, manual=False, retries=0, last_cue="", pending=None, stalled=False):
        if manual:
            reasons, stage = ("manual-fracture",), 4
        elif pending:
            reasons = ("unresolved-after-retries",)
            stage = min(self.settings.rot_max_stage, pending["stage"] + 1)
        else:
            if not self.settings.rot_enabled or turn <= self.until:
                return None
            reasons = self.evidence()
            if stalled:
                reasons = (*reasons, "no-world-progress")
            if not reasons and retries < 3:
                return None
            reasons = reasons or ("rejected-transmissions",)
            stage = min(self.settings.rot_max_stage, self.stage + 1)
        profile = self.theme.rot
        pools = (self.theme.mutations, profile.get("mutate", self.theme.mutations),
                 profile.get("corrupt", self.theme.mutations), profile.get("fracture", self.theme.mutations))
        pool = pools[stage - 1]
        cue = self.rng.choice([item for item in pool if item != last_cue] or pool)
        plan = {"stage": stage, "reason": list(reasons), "cue": cue}
        if stage >= 3:
            concrete, fragments = [], []
            for text in reversed(self.recent):
                for clause in CLAUSE.split(text):
                    line = inline(clause)[:112].strip()
                    key = normalize(line)
                    if not line or any(pattern.search(key) for pattern in SOCIAL.values()):
                        continue
                    if OBJECT.search(line):
                        concrete.append(line)
                    elif len(set(key.split()) - STOP) >= 4:
                        fragments.append(line)
            plan["memories"] = list(dict.fromkeys(concrete + fragments))[:2 if stage == 4 else 1]
        switches = profile.get("switch", [])
        if switches and stage >= 2:
            plan["format"] = self.rng.choice(switches)
        return plan
