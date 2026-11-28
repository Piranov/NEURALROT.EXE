"""A simulated receiver. All frequencies and antenna inputs are generated here."""
from collections import deque
from dataclasses import asdict, dataclass
import math
import random
import time

from .performances import local_record

BINS = 96
ROWS = 38
LEVELS = " .·░▒▓▆▇██"
PALETTE = (17, 18, 19, 25, 31, 37, 43, 76, 220, 231)
BANDS = {
    "shortwave": ("SHORTWAVE NIGHT", 7125, 48, 0.75),
    "amateur": ("AMATEUR BAND", 14225, 85, 1.55),
    "deep-space": ("DEEP SPACE / HIGH GAIN", 1420420, 12, 0.6),
    "cold-war": ("MONITOR STATION 07", 4625, 30, 0.85),
    "extraterrestrial": ("UNASSIGNED SPECTRUM", 91037, 31, 0.95),
    "industrial": ("INDUSTRIAL LINK / LAST CARRIER", 137610, 40, 1.1),
}
KINDS = ("carrier", "wide", "drift", "burst", "sweep", "hop", "beacon", "emerge")


@dataclass
class Signal:
    kind: str
    frequency: float
    bandwidth: float
    amplitude: float
    lifetime: int
    drift: float
    age: int = 0

    def envelope(self):
        gate = {"beacon": self.age % 41 < 13, "burst": self.age % 51 < 18}.get(self.kind, True)
        if not gate:
            return 0.0
        fade = min(1, (self.age + 1) / 33, self.lifetime / 33)
        if self.kind == "emerge":
            fade = min(1, (self.age + 1) / 140, self.lifetime / 100) ** 2
        return self.amplitude * fade


class Spectrum:
    def __init__(self, seed, band, density, noise, bandwidth=0):
        self.seed = seed
        self.band, self.density, self.noise, self.bandwidth = band, density, noise, bandwidth
        self.number = 0
        self.signals = []
        self.rows = deque(maxlen=ROWS)
        self.rare = 0
        rng = random.Random(seed)
        for index in range(max(1, int(density * BANDS[band][3]))):
            signal = self.spawn(rng, KINDS[index % len(KINDS)])
            signal.age = rng.randint(8, 49)
            self.signals.append(signal)

    def spawn(self, rng, kind):
        wide = kind in ("wide", "emerge")
        bandwidth = rng.uniform(0.014, 0.065) if wide else rng.uniform(0.007, 0.016)
        drift = rng.uniform(-0.00042, 0.00042) if kind != "sweep" else rng.choice((-1, 1)) * rng.uniform(0.002, 0.005)
        return Signal(kind, rng.uniform(0.07, 0.93), bandwidth, rng.uniform(0.17, 1.2),
                      rng.randint(110, 1000), drift)

    def advance(self):
        self.number += 1
        rng = random.Random(f"{self.seed}/{self.number}")
        for carrier in self.signals:
            carrier.age += 1
            carrier.lifetime -= 1
            carrier.frequency += carrier.drift
            if not 0.04 < carrier.frequency < 0.96:
                carrier.drift = -carrier.drift
                carrier.frequency = max(0.04, min(0.96, carrier.frequency))
            if carrier.kind == "hop" and carrier.age % 67 == 0:
                carrier.frequency = rng.uniform(0.08, 0.92)
        self.signals = [carrier for carrier in self.signals if carrier.lifetime > 0]
        target = max(1, int(self.density * BANDS[self.band][3]))
        if len(self.signals) < target and self.number % 16 == 0:
            self.signals.append(self.spawn(rng, rng.choice(KINDS)))
        self.rare = max(0, self.rare - 1)
        if self.number % 791 == 0:
            signal = self.spawn(rng, "sweep")
            signal.amplitude = 2.0
            self.signals.append(signal)
            self.rare = 40
        powers = [0.012 + self.noise * (0.017 + rng.random() * 0.075) for _ in range(BINS)]
        for carrier in self.signals:
            level = carrier.envelope()
            middle = carrier.frequency * (BINS - 1)
            sigma = carrier.bandwidth * BINS
            radius = math.ceil(sigma * 3)
            for index in range(max(0, int(middle) - radius), min(BINS, int(middle) + radius + 1)):
                powers[index] += level * math.exp(-0.5 * ((index - middle) / sigma) ** 2)
        row = "".join(str(min(9, int(7 * math.log1p(13 * power) / math.log(14)))) for power in powers)
        self.rows.append(row)

    def frame(self):
        label, center, span, _ = BANDS[self.band]
        return {"label": label, "center": center, "span": self.bandwidth or span,
                "waterfall": list(self.rows), "rare": self.rare > 0, "sweep": self.number}

    def snapshot(self):
        return {"seed": self.seed, "number": self.number, "signals": [asdict(signal) for signal in self.signals],
                "rare": self.rare, "band": self.band, "density": self.density, "noise": self.noise,
                "bandwidth": self.bandwidth}

    def restore(self, state, frame):
        if not isinstance(state.get("seed"), str) or type(state.get("number")) is not int:
            return
        self.seed, self.number = state["seed"][:64], max(0, state["number"])
        if isinstance(state.get("band"), str) and state["band"] in BANDS:
            self.band = state["band"]
        for key, minimum, limit in (("density", 1, 20), ("noise", 0, 1), ("bandwidth", 0, 20000)):
            value = state.get(key)
            allowed = (int,) if key == "density" else (int, float)
            if type(value) in allowed and minimum <= value <= limit:
                setattr(self, key, value)
        self.rare = min(40, max(0, state["rare"])) if type(state.get("rare")) is int else 0
        recovered = []
        signals = state.get("signals")
        for entry in signals[:40] if isinstance(signals, list) else ():
            try:
                item = Signal(**entry)
                if (item.kind in KINDS and 0 <= item.frequency <= 1 and 0.001 <= item.bandwidth <= 0.2
                        and 0 <= item.amplitude <= 3 and abs(item.drift) <= 0.1
                        and type(item.age) is int and 0 <= item.age <= 2000
                        and type(item.lifetime) is int and 0 < item.lifetime <= 2000):
                    recovered.append(item)
            except (TypeError, ValueError):
                continue
        self.signals = recovered
        if valid_frame(frame):
            self.rows.extend(frame["waterfall"])


def valid_frame(frame):
    if not isinstance(frame, dict) or not isinstance(frame.get("label"), str) or len(frame["label"]) > 60:
        return False
    rows = frame.get("waterfall")
    return (isinstance(rows, list) and 0 < len(rows) <= ROWS
            and all(type(row) is str and len(row) == BINS and set(row) <= set("0123456789") for row in rows)
            and type(frame.get("rare")) is bool and type(frame.get("sweep")) is int
            and 0 <= frame["sweep"] <= 10**15
            and all(type(frame.get(key)) in (float, int) and 0 < frame[key] <= 10**8 for key in ("center", "span")))


def columns(row, width):
    return [max(map(int, row[col * BINS // width:max(col * BINS // width + 1, (col + 1) * BINS // width)]))
            for col in range(width)]


def spectrum_live(theme, settings, archive, view, session, turns, previous, deadline):
    sim = Spectrum(session, settings.spectrum_band, settings.spectrum_density, settings.spectrum_noise,
                   settings.spectrum_bandwidth)
    number = previous["turn"] if previous else 0
    if previous:
        sim.restore(previous.get("world") or {}, previous.get("spectrum"))
    offset = previous["elapsed"] if previous else 0
    start = time.monotonic() - offset
    period = 1 / settings.spectrum_fps
    remaining = turns
    checkpoint = time.monotonic() + 1.0
    while (not turns or remaining) and time.monotonic() < deadline:
        began = time.monotonic()
        sim.advance()
        frame = sim.frame()
        view.scan(frame)
        if began >= checkpoint or (deadline < float("inf") and began + period >= deadline):
            number += 1
            text = "\n".join("".join(LEVELS[int(value)] for value in row) for row in frame["waterfall"][-8:])
            record = local_record(theme, session, number, text, began - start, time.monotonic() - start)
            record.update(spectrum=frame, world=sim.snapshot())
            archive.append(record)
            view.commit(record)
            checkpoint = began + 1
            if turns:
                remaining -= 1
        view.wait(max(0, min(began + period, deadline) - time.monotonic()))
