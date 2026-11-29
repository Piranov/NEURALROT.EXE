import os
import re
import sys
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path
from string import Template

from .art import GENERATORS
from .protocol import FORMATS, METRICS

ROOT = Path(__file__).resolve().parent.parent
WINDOWS = sys.platform == "win32"
if WINDOWS:
    appdata = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    local_appdata = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    default_config = appdata
    default_state = local_appdata
else:
    default_config = Path.home() / ".config"
    default_state = Path.home() / ".local/state"

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", default_config)) / "neuralrot"
CONFIG = CONFIG_DIR / "config.toml"
STATE = Path(os.environ.get("XDG_STATE_HOME", default_state)) / "neuralrot"
if WINDOWS:
    STATE /= "recordings"
MODELS = ROOT / ".runtime/models"
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
MODEL_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_./:-]{0,127}")
PERFORMANCES = {
    "dialogue": "required", "adventure": "required", "dream-adventure": "required", "lost-adventure": "required",
    "ledger": "required", "romance": "required",
    "romance-link": "required", "irc": "required", "irc-channel": "required", "shell": "required", "linux-shell": "required", "cats": "optional", "morse": "optional",
    "equations": "none", "spectrum": "none", "novograd": "required", "paranoia": "required", "artpack": "required",
}
SPECTRUM_BANDS = ("shortwave", "amateur", "deep-space", "cold-war", "extraterrestrial", "industrial")
PACK_DEFAULTS = {
    "model_assist": False, "rotation_seconds": 0.0, "cat_intensity": 3,
    "morse_wpm": 24, "morse_timing": False, "equation_mode": "mixed",
    "equation_depth": 3, "equation_width": 67, "spectrum_band": "shortwave",
    "spectrum_fps": 12, "spectrum_bandwidth": 0.0, "spectrum_density": 8, "spectrum_noise": 0.35,
}


@dataclass
class Settings:
    theme: str
    model: str
    mode: str
    format: str
    endpoint: str
    threads: int
    context: int
    tokens: int
    explorer_tokens: int
    temperature: float
    top_p: float
    top_k: int
    repeat_penalty: float
    history_pairs: int
    history_chars: int
    pause: float
    duty_cycle: float
    timeout: float
    typing_ms: int
    glitch_chance: float
    mutation_every: int
    rot_enabled: bool
    rot_window: int
    rot_cooldown: int
    rot_sensitivity: float
    rot_max_stage: int
    surrealism: float
    procedural: bool
    artifact_every: int
    artifact_senses: float
    segment_kib: int
    storage_mib: int
    max_segments: int
    auto_resume: bool
    model_assist: bool
    rotation_seconds: float
    cat_intensity: int
    morse_wpm: int
    morse_timing: bool
    equation_mode: str
    equation_depth: int
    equation_width: int
    spectrum_band: str
    spectrum_fps: int
    spectrum_bandwidth: float
    spectrum_density: int
    spectrum_noise: float

    def validate(self):
        limits = {
            "threads": (1, 32), "context": (768, 16384), "tokens": (16, 512),
            "explorer_tokens": (8, 512),
            "temperature": (0, 2), "top_p": (0.01, 1), "top_k": (1, 200),
            "repeat_penalty": (1, 2), "history_pairs": (0, 16),
            "history_chars": (600, 24000), "pause": (0, 300),
            "duty_cycle": (0.01, 1), "timeout": (2, 300), "typing_ms": (0, 100),
            "glitch_chance": (0, 0.1), "mutation_every": (0, 1000),
            "rot_window": (4, 12), "rot_cooldown": (1, 64), "rot_sensitivity": (0, 1),
            "rot_max_stage": (1, 4), "surrealism": (0, 1), "artifact_every": (0, 1000),
            "artifact_senses": (0, 1),
            "segment_kib": (64, 8192), "storage_mib": (1, 1024),
            "max_segments": (1, 512),
            "rotation_seconds": (0, 86400), "cat_intensity": (1, 5), "morse_wpm": (5, 45),
            "equation_depth": (1, 5), "equation_width": (24, 120), "spectrum_fps": (1, 24),
            "spectrum_bandwidth": (0, 20000), "spectrum_density": (1, 20), "spectrum_noise": (0, 1),
        }
        for key, (low, high) in limits.items():
            value = getattr(self, key)
            expected = type(DEFAULTS[key])
            if type(value) not in ((int, float) if expected is float else (expected,)) or not low <= value <= high:
                raise ValueError(f"{key} must be between {low} and {high}")
        for field in fields(self):
            value = getattr(self, field.name)
            expected = type(DEFAULTS[field.name])
            if expected in (bool, str) and type(value) is not expected:
                raise ValueError(f"{field.name} must be {expected.__name__}")
        if not MODEL_ID.fullmatch(self.model) or self.model.endswith(":cloud"):
            raise ValueError("expected a local Ollama model name")
        if not SLUG.fullmatch(self.theme) or self.mode not in ("eternal", "observe", "screensaver"):
            raise ValueError("invalid theme ID or mode")
        if self.format not in ("completion", "chat"):
            raise ValueError("format must be completion or chat")
        if self.equation_mode not in ("mixed", "coherent", "surreal") or self.spectrum_band not in SPECTRUM_BANDS:
            raise ValueError("unknown equation mode or spectrum band")
        if self.segment_kib > self.storage_mib * 1024:
            raise ValueError("segment_kib must fit within storage_mib")
        if self.tokens > self.context // 2:
            raise ValueError("tokens must fit within half the context")
        return self


def read_toml(path):
    with path.open("rb") as handle:
        return tomllib.load(handle)


DEFAULTS = PACK_DEFAULTS | read_toml(ROOT / "config.example.toml")


def load_settings(path=None, *, theme_defaults=None, **overrides):
    data = read_toml(path) if path is not None else read_toml(CONFIG) if CONFIG.is_file() else {}
    unknown = data.keys() - DEFAULTS.keys()
    if unknown:
        raise ValueError(f"unknown settings: {', '.join(sorted(unknown))}")
    return Settings(**(DEFAULTS | (theme_defaults or {}) | data |
                       {k: v for k, v in overrides.items() if v is not None})).validate()


@dataclass(frozen=True)
class Theme:
    id: str
    name: str
    line: str
    explorer: str
    system: str
    signal: str
    palette: tuple[int, int, int]
    seed: str
    explorer_prompt: str = ""
    system_prompt: str = ""
    mutations: list[str] = field(default_factory=list)
    explorer_example: list[str] | None = None
    system_example: list[str] | None = None
    presentation: str = "terminal"
    background: int = -1
    seal_signatures: bool = False
    finish_sentences: bool | list[str] = False
    status: str = "RING/0  LINK $integrity  SECTOR $sector  TX $count"
    artifacts: list[str] = field(default_factory=list)
    explorer_frame: str = "Type the next command or message."
    system_frame: str = "Print the terminal's response."
    sampling: dict = field(default_factory=dict)
    rot: dict = field(default_factory=dict)
    performance: str = "dialogue"
    chrome: str = "full"
    weight: float = 1.0
    dwell_seconds: float = 0.0

    @property
    def backend_policy(self):
        return PERFORMANCES[self.performance]

    def protects_sentences(self, role):
        if isinstance(self.finish_sentences, list):
            return role in self.finish_sentences
        return self.finish_sentences

    def snapshot(self):
        return {key: getattr(self, key) for key in ("id", "name", "line", "explorer", "system", "signal",
                                                  "palette", "background", "seed", "presentation", "status",
                                                  "performance", "chrome")}


def theme_paths():
    paths = {path.stem: path for path in (ROOT / "themes").glob("*.toml")}
    paths.update({path.stem: path for path in (CONFIG_DIR / "themes").glob("*.toml") if SLUG.fullmatch(path.stem)})
    return paths


def load_theme(theme_id):
    path = theme_paths().get(theme_id)
    if path is None:
        raise ValueError(f"unknown theme {theme_id!r}; see --list-themes")
    try:
        theme = Theme(id=theme_id, **read_toml(path))
    except TypeError as error:
        raise ValueError(f"{path}: {error}") from error
    if not isinstance(theme.performance, str) or theme.performance not in PERFORMANCES or theme.chrome not in ("full", "channel", "bare"):
        raise ValueError(f"{path}: unknown performance or chrome")
    for value, lower, upper in ((theme.weight, 0, 100), (theme.dwell_seconds, 0, 86400)):
        if type(value) not in (int, float) or not lower <= value <= upper:
            raise ValueError(f"{path}: invalid rotation weight or dwell time")
    limits = {"name": 32, "line": 72, "explorer": 18, "system": 18, "signal": 22,
              "seed": 360, "explorer_prompt": 520, "system_prompt": 520,
              "explorer_frame": 100, "system_frame": 100, "status": 95, "presentation": 24}
    for key, limit in limits.items():
        value = getattr(theme, key)
        if value == "" and (key.endswith("_prompt") and theme.backend_policy == "none"
                            or key == "system_prompt" and theme.performance == "linux-shell"
                            or theme.performance == "artpack" and key in ("explorer_prompt", "seed", "status")):
            continue
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise ValueError(f"{path}: {key} must contain 1–{limit} characters")
    for example in (theme.explorer_example, theme.system_example):
        if example is not None and (not isinstance(example, list) or len(example) != 2 or
                                    any(not isinstance(line, str) or not 1 <= len(line) <= 300 for line in example)):
            raise ValueError(f"{path}: example requires an input and output up to 300 characters each")
    if not isinstance(theme.palette, list) or len(theme.palette) != 3 or any(
        type(color) is not int or not 0 <= color <= 255 for color in theme.palette
    ):
        raise ValueError(f"{path}: palette requires three ANSI color indices")
    if type(theme.background) is not int or not -1 <= theme.background <= 255:
        raise ValueError(f"{path}: background requires an ANSI color index or -1 for the terminal default")
    if type(theme.seal_signatures) is not bool:
        raise ValueError(f"{path}: seal_signatures must be boolean")
    finish = theme.finish_sentences
    if type(finish) is not bool and (
        not isinstance(finish, list) or not 1 <= len(finish) <= 2
        or any(role not in ("explorer", "system") for role in finish)
    ):
        raise ValueError(f"{path}: finish_sentences must be boolean or a list of roles")
    min_mutations = int(theme.backend_policy == "required" and theme.performance not in
                        ("lost-adventure", "romance-link", "irc-channel", "linux-shell", "artpack"))
    if not isinstance(theme.mutations, list) or not min_mutations <= len(theme.mutations) <= 32 or any(
        not isinstance(item, str) or not 1 <= len(item) <= 160 for item in theme.mutations
    ):
        raise ValueError(f"{path}: expected 1–32 mutation strings up to 160 characters")
    status = Template(theme.status)
    if theme.presentation not in FORMATS or not status.is_valid() or set(status.get_identifiers()) - METRICS:
        raise ValueError(f"{path}: invalid presentation or telemetry template")
    if not isinstance(theme.artifacts, list) or len(theme.artifacts) > len(GENERATORS) or any(
        not isinstance(item, str) or item not in GENERATORS for item in theme.artifacts
    ):
        raise ValueError(f"{path}: unknown procedural artifact")
    tuning = {"temperature", "top_p", "top_k", "repeat_penalty", "tokens", "explorer_tokens",
              "pause", "typing_ms", "glitch_chance", "artifact_every", "artifact_senses",
              "history_pairs", "history_chars"} | (
                  set(PACK_DEFAULTS) - {"rotation_seconds", "model_assist"}
              )
    if not isinstance(theme.sampling, dict) or theme.sampling.keys() - tuning:
        raise ValueError(f"{path}: unknown theme sampling setting")
    Settings(**(DEFAULTS | theme.sampling)).validate()
    validate_rot(theme.rot, path)
    return theme


def validate_rot(profile, path):
    if not isinstance(profile, dict) or profile.keys() - {"pressure", "cooldown", "switch", "mutate", "corrupt",
                                                          "fracture", "ignore_social"}:
        raise ValueError(f"{path}: unknown ROT profile setting")
    ignore = profile.get("ignore_social", [])
    if not isinstance(ignore, list) or len(ignore) > 8 or any(
        name not in ("apology", "gratitude", "praise", "encouragement", "greeting", "farewell",
                     "agreement", "assistant") for name in ignore
    ):
        raise ValueError(f"{path}: invalid social signals in ROT profile")
    pressure, cooldown = profile.get("pressure", 1), profile.get("cooldown", 0)
    if type(pressure) not in (float, int) or not 0.25 <= pressure <= 2:
        raise ValueError(f"{path}: ROT pressure must be between 0.25 and 2")
    if type(cooldown) is not int or not 0 <= cooldown <= 12:
        raise ValueError(f"{path}: ROT cooldown must be between 0 and 12")
    switches = profile.get("switch", [])
    if not isinstance(switches, list) or len(switches) > 8 or any(
        not isinstance(item, str) or item not in FORMATS for item in switches
    ):
        raise ValueError(f"{path}: invalid ROT format switch")
    for key in ("mutate", "corrupt", "fracture"):
        if key in profile and (not isinstance(profile[key], list) or not 1 <= len(profile[key]) <= 16 or any(
            not isinstance(item, str) or not 1 <= len(item) <= 160 for item in profile[key]
        )):
            raise ValueError(f"{path}: {key} requires 1–16 events up to 160 characters")
