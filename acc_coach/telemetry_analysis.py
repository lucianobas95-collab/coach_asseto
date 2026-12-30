"""Analyze laps, tyres and driving inputs for console and desktop reports."""

from collections import defaultdict
from dataclasses import dataclass
from itertools import pairwise
from statistics import median
from typing import NamedTuple

from .track_segments import segment_index

MIN_LAP_MS = 30_000
PRESSURE_RANGE = (26.0, 27.0)
TEMP_RANGE = (75.0, 95.0)
PRESSURE_TARGET = 26.5
WHEELS = (
    ("Dianteiro Esq (FL)", "pressure_fl", "temperature_fl"),
    ("Dianteiro Dir (FR)", "pressure_fr", "temperature_fr"),
    ("Traseiro  Esq (RL)", "pressure_rl", "temperature_rl"),
    ("Traseiro  Dir (RR)", "pressure_rr", "temperature_rr"),
)


def format_lap_time(ms):
    if ms <= 0:
        return "--:--.---"
    minutes = int(ms // 60000)
    seconds = (ms % 60000) / 1000
    return f"{minutes}:{seconds:06.3f}"


@dataclass(frozen=True)
class LapSeries:
    """Retain only the four channels needed by the chart."""

    number: int
    time_ms: int
    positions: tuple[float, ...]
    speed: tuple[float, ...]
    gas: tuple[float, ...]
    brake: tuple[float, ...]

    @classmethod
    def from_samples(cls, number, time_ms, samples):
        ordered = sorted(
            (sample for sample in samples if "track_position" in sample),
            key=lambda sample: sample["track_position"],
        )
        return cls(
            number,
            time_ms,
            tuple(sample["track_position"] for sample in ordered),
            tuple(sample["speed"] for sample in ordered),
            tuple(sample["gas"] for sample in ordered),
            tuple(sample["brake"] for sample in ordered),
        )


class LapComparison(NamedTuple):
    best: LapSeries
    other: LapSeries


def _timed_lap(samples, minimum_samples):
    """ACC may reset the timer without changing the out-lap number."""
    start = None
    previous = 0
    complete = None
    for i, sample in enumerate(samples):
        time_ms = sample["time_ms"]
        if previous - time_ms > MIN_LAP_MS:
            start = None
        previous = time_ms
        position = sample.get("track_position")
        if position is None:
            continue
        if start is None and 0 <= position <= 0.15:
            start = i
        if start is not None and 0.85 <= position <= 1 and time_ms > MIN_LAP_MS:
            if i - start + 1 >= minimum_samples:
                complete = start, i + 1
    if complete is None:
        return None
    start, end = complete
    return samples[start:end]


class LapAnalysis:
    """Keep all tyre readings but only time laps that include the start and finish."""

    def __init__(self, samples, *, minimum_samples=15):
        groups = defaultdict(list)
        for sample in samples:
            groups[sample["lap"]].append(sample)
        self.laps = dict(sorted(groups.items()))
        self.complete = {}
        self.times = {}
        for number, lap in self.laps.items():
            timed = _timed_lap(lap, minimum_samples)
            if timed:
                self.complete[number] = timed
                self.times[number] = max(sample["time_ms"] for sample in timed)

    def warm_samples(self, skip):
        # Keep at least the final lap, even in short sessions.
        laps = list(self.laps.values())
        return [sample for lap in laps[min(skip, len(laps) - 1) :] for sample in lap]

    def comparison(self):
        if not self.times:
            return None
        best = min(self.times, key=self.times.get)
        other = next((lap for lap in reversed(self.times) if lap != best), best)

        def series(number):
            return LapSeries.from_samples(number, self.times[number], self.complete[number])

        reference = series(best)
        return LapComparison(reference, reference if best == other else series(other))


def diagnose_tyre_pressure(pressure, *, compact=False):
    low, high = PRESSURE_RANGE
    if low <= pressure <= high:
        return ("IDEAL (26.0 - 27.0 psi)" if compact else "IDEAL  (dentro da janela 26.0 - 27.0 psi)"), None
    pressure_delta = PRESSURE_TARGET - pressure
    clicks = abs(round(pressure_delta * 10))
    label, direction = ("BAIXA", "SUBIR") if pressure_delta > 0 else ("ALTA", "BAIXAR")
    unit = "clq" if compact else "cliques"
    width = 5 if compact else 6
    text = f"{label:<{width}} -> {direction} {clicks} {unit} ({pressure_delta:+.2f} psi)"
    return text, f"{direction} {clicks} cliques"


def diagnose_tyre_temperature(temperature, *, compact=False):
    if temperature < TEMP_RANGE[0]:
        return ("FRIO" if compact else "FRIO   (considere fechar 1 ponto do duto de freio)"), "cold"
    if temperature > TEMP_RANGE[1]:
        return ("QUENTE" if compact else "QUENTE (considere abrir 1 ponto do duto de freio)"), "hot"
    return "IDEAL", "ideal"


def duct_actions(states, *, explain=False):
    for axle, wheels in (("dianteiro", WHEELS[:2]), ("traseiro", WHEELS[2:])):
        pair = [states[name] for name, _, _ in wheels]
        if "hot" in pair:
            action = "ABRIR"
            reason = f"pneu {axle} passou de 95 C"
        elif pair == ["cold", "cold"]:
            action = "FECHAR"
            reason = f"{axle}s abaixo de 75 C"
        else:
            continue
        suffix = f" ({reason})" if explain else ""
        yield f"Duto {axle}: {action} 1 ponto{suffix}"


@dataclass(frozen=True)
class TyreReading:
    name: str
    pressure: float
    minimum: float
    maximum: float
    temperature: float


def tyre_readings(samples, *, aggregate=median):
    readings = []
    for name, pressure, temperature in WHEELS:
        pressures = [sample[pressure] for sample in samples]
        temperatures = [sample[temperature] for sample in samples]
        readings.append(
            TyreReading(name, aggregate(pressures), min(pressures), max(pressures), aggregate(temperatures))
        )
    return readings


def tyre_report(samples, *, compact=False):
    """Use medians in the pit report and arithmetic means in the console."""

    def average(values):
        return sum(values) / len(values)

    pressures, temperatures, actions = [], [], []
    states = {}
    for reading in tyre_readings(samples, aggregate=median if compact else average):
        name = reading.name
        diagnosis, action = diagnose_tyre_pressure(reading.pressure, compact=compact)
        if action:
            actions.append(f"Pressao {name}: {action}")
        spread = f" [{reading.minimum:.1f}-{reading.maximum:.1f}]" if compact else ""
        pressures.append(f"{name}: {reading.pressure:5.2f} psi{spread} | {diagnosis}")
        text, states[name] = diagnose_tyre_temperature(reading.temperature, compact=compact)
        temperatures.append(f"{name}: {reading.temperature:5.1f} C | {text}")
    actions.extend(duct_actions(states, explain=not compact))
    return pressures, temperatures, actions


def active_percent(samples, key):
    return sum(1 for sample in samples if sample[key] > 0) / len(samples) * 100


def electronics_summary(samples):
    return (
        active_percent(samples, "tc"),
        active_percent(samples, "abs"),
        max(sample["speed"] for sample in samples),
    )


def analyze_segments(lap_samples, segment_count=10):
    if segment_count <= 0:
        raise ValueError("A quantidade de trechos deve ser positiva.")
    segments = [[] for _ in range(segment_count)]
    for sample in lap_samples:
        index = segment_index(sample["track_position"], segment_count)
        segments[index].append(sample)

    summary = []
    for i, segment_samples in enumerate(segments):
        if len(segment_samples) < 2:
            summary.append(None)
            continue

        # Ignore timer jumps longer than five seconds.
        segment_samples.sort(key=lambda sample: sample["track_position"])
        segment_time_ms = 0
        for previous, current in pairwise(segment_samples):
            elapsed_ms = current["time_ms"] - previous["time_ms"]
            if 0 <= elapsed_ms <= 5000:
                segment_time_ms += elapsed_ms

        average_speed = sum(sample["speed"] for sample in segment_samples) / len(segment_samples)
        average_brake = sum(sample["brake"] for sample in segment_samples) / len(segment_samples)
        average_throttle = sum(sample["gas"] for sample in segment_samples) / len(segment_samples)
        summary.append(
            {
                "segment": i + 1,
                "start_pct": i * 100 // segment_count,
                "end_pct": (i + 1) * 100 // segment_count,
                "time_ms": segment_time_ms,
                "average_speed": average_speed,
                "average_brake": average_brake,
                "average_throttle": average_throttle,
            }
        )
    return summary
