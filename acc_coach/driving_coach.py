"""Evaluate driving performance independently of hardware and presentation."""

from dataclasses import dataclass

from .telemetry_analysis import MIN_LAP_MS
from .track_segments import segment_index, segment_names, valid_segment_duration

START_MESSAGE = "Coach de pista iniciado. Aguardando o jogo."
CONNECTED_MESSAGE = "Conectado. Boa sessão."


@dataclass(slots=True)
class SegmentStats:
    """Accumulate segment statistics without retaining individual frames."""

    count: int = 0
    speed_sum: float = 0
    min_speed: float = float("inf")
    gas_sum: float = 0
    max_brake: float = 0
    tc_count: int = 0
    abs_count: int = 0
    first_brake: float | None = None
    last_gas: float | None = None

    def add(self, physics, position):
        brake = physics.brake * 100
        gas = physics.gas * 100
        self.count += 1
        self.speed_sum += physics.speed_kmh
        self.min_speed = min(self.min_speed, physics.speed_kmh)
        self.gas_sum += gas
        self.max_brake = max(self.max_brake, brake)
        self.tc_count += physics.tc > 0
        self.abs_count += physics.abs > 0
        if brake >= 15 and self.first_brake is None:
            self.first_brake = position
        if gas >= 80:
            self.last_gas = position

    def summary(self, duration):
        if not self.count:
            return None
        return {
            "time_ms": int(duration),
            "min_speed": round(self.min_speed, 1),
            "average_speed": round(self.speed_sum / self.count, 1),
            "average_throttle": round(self.gas_sum / self.count, 1),
            "max_brake": round(self.max_brake, 1),
            "tc_pct": round(self.tc_count / self.count * 100, 1),
            "abs_pct": round(self.abs_count / self.count * 100, 1),
            "brake_position": round(self.first_brake, 4) if self.first_brake is not None else None,
            "throttle_position": round(self.last_gas, 4) if self.last_gas is not None else None,
        }


def explain_segment_delta(current, reference, lost_time=True):
    """Return the highest scoring explanation for the segment time difference."""
    if not current or not reference:
        return ""

    def difference(field):
        delta = current.get(field, 0) - reference.get(field, 0)
        return -delta if lost_time else delta

    candidates = []
    speed_delta = difference("min_speed")
    if speed_delta >= 3.5:
        reason = (
            f"passou {round(speed_delta)} quilômetros por hora mais lento"
            if lost_time
            else f"carregou {round(speed_delta)} quilômetros por hora a mais"
        )
        candidates.append((speed_delta * 1.3, reason))

    gas = difference("average_throttle")
    if gas >= 6:
        reason = "acelerou mais tarde na saída" if lost_time else "acelerou mais cedo na saída"
        candidates.append((gas * 0.9, reason))

    if current.get("brake_position") is not None and reference.get("brake_position") is not None:
        braking_delta = difference("brake_position")
        if 0.0025 <= braking_delta < 0.05:
            candidates.append((braking_delta * 2000, "freou mais cedo" if lost_time else "freou mais tarde"))

    tc = -difference("tc_pct")
    if tc >= 12:
        candidates.append((tc * 0.5, "TC segurou mais na saída" if lost_time else "menos intervenção do TC"))

    abs_delta = -difference("abs_pct")
    if abs_delta >= 10:
        candidates.append(
            (abs_delta * 0.45, "ABS atuou mais na freada" if lost_time else "freada mais limpa no ABS")
        )

    return max(candidates, key=lambda item: item[0], default=(0, ""))[1]


class DrivingCoach:
    def __init__(self, say, *, detailed=False):
        self.say = say
        self.detailed = detailed
        self.start_track("")

    def start_track(self, track, references=None):
        self.last_warning = float("-inf")
        self.names = segment_names(track)
        self.references = dict(references or {})
        self.reset_lap()

    def reset_lap(self, completed=-1):
        self.last_lap = completed
        self.segment = None
        self.start_ms = 0
        self.lap_segments = {}

    def process(self, frame, now, *, new_sample=True, on_lap=None):
        if not frame.on_track:
            return
        physics, graphics = frame.physics, frame.graphics
        if graphics.completed_laps != self.last_lap:
            self._change_lap(graphics, on_lap)

        current = segment_index(graphics.track_position)
        # Track position can wrap one frame before the lap counter advances.
        if current == 0 and self.segment == len(self.names) - 1 and graphics.current_lap_ms < self.start_ms:
            return
        if current != self.segment:
            if self.segment is not None and current == self.segment + 1:
                self._finish_segment(graphics.current_lap_ms)
            self.segment = current
            self.start_ms = graphics.current_lap_ms
            self.stats = SegmentStats()

        if self.detailed and new_sample:
            self.stats.add(physics, graphics.track_position)
        self._tyres(physics.tyre_pressures, now)

    def _change_lap(self, graphics, on_lap):
        completed = graphics.completed_laps
        threshold = MIN_LAP_MS if self.detailed else 0
        if self.last_lap >= 0 and completed == self.last_lap + 1 and graphics.last_lap_ms > threshold:
            # The current lap timer has already reset at the finish line.
            if self.segment == len(self.names) - 1:
                self._finish_segment(graphics.last_lap_ms)
            seconds = graphics.last_lap_ms / 1000
            self.say(f"Volta {completed}. {int(seconds // 60)} e {seconds % 60:.1f}.")
            if on_lap:
                on_lap(graphics, self.lap_segments)
        self.reset_lap(completed)

    def _finish_segment(self, end_ms):
        duration = end_ms - self.start_ms
        if not valid_segment_duration(duration):
            return
        index = self.segment
        summary = self.stats.summary(duration) if self.detailed else {"time_ms": duration}
        if not summary:
            return
        if self.detailed:
            self.lap_segments[index] = summary
        previous = self.references.get(index)
        if previous is None:
            self.references[index] = summary
            return

        delta = (duration - previous["time_ms"]) / 1000
        if abs(delta) < 0.25:
            return
        if delta < 0:
            self.references[index] = summary
        action = "Perdeu" if delta > 0 else "Ganhou"
        reason = explain_segment_delta(summary, previous, lost_time=delta > 0) if self.detailed else ""
        prefix = f"{action} {abs(delta):.1f}"
        if reason:
            self.say(f"{prefix} em {self.names[index]}, {reason}.")
        else:
            self.say(f"{prefix} segundos em {self.names[index]}.")

    def _tyres(self, pressures, now):
        if now - self.last_warning <= 60 or self.last_lap < 1:
            return
        low, high = (26.0, 27.2) if self.detailed else (25.8, 27.3)
        if min(pressures) < low:
            limit = "da janela ideal" if self.detailed else "de vinte e seis"
            self.say(f"Atenção, pneu abaixo {limit}.")
        elif max(pressures) > high:
            limit = "da janela ideal" if self.detailed else "de vinte e sete vírgula dois"
            self.say(f"Atenção, pneu acima {limit}.")
        else:
            return
        self.last_warning = now
