import os
import re
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "neuralrot"
CONFIG = CONFIG_DIR / "config.toml"
STATE = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "neuralrot"
MODELS = ROOT / ".runtime/models"
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
MODEL_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_./:-]{0,127}")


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
    segment_kib: int
    storage_mib: int
    max_segments: int
    auto_resume: bool

    def validate(self):
        limits = {
            "threads": (1, 32), "context": (768, 16384), "tokens": (16, 512),
            "explorer_tokens": (8, 512),
            "temperature": (0, 2), "top_p": (0.01, 1), "top_k": (1, 200),
            "repeat_penalty": (1, 2), "history_pairs": (0, 16),
            "history_chars": (600, 24000), "pause": (0, 300),
            "duty_cycle": (0.01, 1), "timeout": (2, 300), "typing_ms": (0, 100),
            "glitch_chance": (0, 0.1), "mutation_every": (0, 1000),
            "segment_kib": (64, 8192), "storage_mib": (1, 1024),
            "max_segments": (1, 512),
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
        if self.segment_kib > self.storage_mib * 1024:
            raise ValueError("segment_kib must fit within storage_mib")
        if self.tokens > self.context // 2:
            raise ValueError("tokens must fit within half the context")
        return self


def read_toml(path):
    with path.open("rb") as handle:
        return tomllib.load(handle)


DEFAULTS = read_toml(ROOT / "config.example.toml")


def load_settings(path=None, **overrides):
    data = read_toml(path) if path is not None else read_toml(CONFIG) if CONFIG.is_file() else {}
    unknown = data.keys() - DEFAULTS.keys()
    if unknown:
        raise ValueError(f"unknown settings: {', '.join(sorted(unknown))}")
    return Settings(**(DEFAULTS | data | {k: v for k, v in overrides.items() if v is not None})).validate()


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
    explorer_prompt: str
    system_prompt: str
    mutations: tuple[str, ...]
    explorer_example: list[str] | None = None
    system_example: list[str] | None = None

    def snapshot(self):
        return {key: getattr(self, key) for key in ("id", "name", "line", "explorer", "system", "signal", "palette", "seed")}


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
    limits = {"name": 24, "line": 72, "explorer": 18, "system": 18, "signal": 22,
              "seed": 360, "explorer_prompt": 520, "system_prompt": 520}
    for key, limit in limits.items():
        value = getattr(theme, key)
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
    if not isinstance(theme.mutations, list) or not 1 <= len(theme.mutations) <= 32 or any(
        not isinstance(item, str) or not 1 <= len(item) <= 160 for item in theme.mutations
    ):
        raise ValueError(f"{path}: expected 1–32 mutation strings up to 160 characters")
    return theme
