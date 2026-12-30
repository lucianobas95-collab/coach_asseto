"""Combine practice, qualifying and race telemetry for the desktop app."""

import time
from dataclasses import dataclass

from .driving_coach import DrivingCoach
from .shared_memory import TelemetryFrame
from .telemetry_analysis import MIN_LAP_MS, format_lap_time


@dataclass(frozen=True)
class DashboardState:
    track: str
    frame: TelemetryFrame
    reference_ms: int
    gaps: tuple[float | None, float | None]


class RaceWeekend:
    def __init__(self, recorder, references, standings, *, say, log, display, clock=time.monotonic):
        self.recorder = recorder
        self.references = references
        self.standings = standings
        self.say = say
        self.log = log
        self.display = display
        self.clock = clock
        self.coach = DrivingCoach(say, detailed=True)
        self._reset()

    def _reset(self):
        self.car = ""
        self.track = ""
        self.session = -1
        self.offset = 0
        self.best_ms = 0
        self.last_update = float("-inf")

    def disconnect(self):
        self.recorder.close()
        self.standings.clear()
        self._reset()

    def _starts_weekend(self, track, graphics):
        if track and track != self.track:
            return True
        if not self.track:
            return False
        # Returning to an earlier phase starts a new weekend.
        if 0 <= graphics.session < self.session <= 2:
            return True
        return (
            self.session == graphics.session == 2 and self.coach.last_lap > 0 and graphics.completed_laps == 0
        )

    def _start(self, track, session):
        self.standings.clear()
        self.track = track
        self.session = session
        self.offset = 0
        self.best_ms, segments = self.references.load(track)
        self.coach.start_track(track, segments)
        if self.best_ms:
            self.log(f"Referencia carregada ({track}): {format_lap_time(self.best_ms)}")
        else:
            self.log(f"Sem referencia salva para {track} ainda.")
        self.recorder.start(track)
        self.say(f"Novo fim de semana em {track.replace('_', ' ')}.")

    def _advance(self, graphics):
        self.offset += self.coach.last_lap + 1
        self.standings.clear()
        self.session = graphics.session
        self.coach.reset_lap()
        self.recorder.reset_packets()
        self.log("Nova sessao no mesmo fim de semana (dados acumulados).")

    def process(self, frame: TelemetryFrame):
        graphics = frame.graphics
        if graphics.session < 0:
            return  # Ignore transient states while the game loads.
        track = frame.static.track.strip()
        if self._starts_weekend(track, graphics):
            self.car = ""
            self._start(track or self.track, graphics.session)
        elif self.track and graphics.session != self.session:
            self._advance(graphics)

        self.car = frame.static.car_model.strip() or self.car
        now = self.clock()
        if now - self.last_update > 0.25:
            self.last_update = now
            lap_ms = graphics.last_lap_ms if graphics.last_lap_ms > MIN_LAP_MS else graphics.best_lap_ms
            gaps = self.standings.gaps(graphics.position, lap_ms)
            self.display(DashboardState(self.track, frame, self.best_ms, gaps))

        if self.track:
            recorded = self.recorder.record(frame, self.offset)
            self.coach.process(frame, now, new_sample=recorded, on_lap=self._complete_lap)

    def _complete_lap(self, graphics, segments):
        lap_ms = graphics.last_lap_ms
        try:
            self.references.record_lap(self.track, self.car, lap_ms)
        except (OSError, ValueError):
            self.log("Não foi possível atualizar o histórico.")

        if (not self.best_ms or lap_ms < self.best_ms) and len(segments) >= 8:
            try:
                self.references.save(self.track, lap_ms, segments)
            except OSError:
                self.log("Não foi possível salvar a referência.")
            else:
                self.best_ms = lap_ms
                self.coach.references = dict(segments)
                self.say(f"Nova referência salva! {format_lap_time(lap_ms)}.")

        position = graphics.position
        front, back = self.standings.gaps(position, lap_ms)
        if front is not None and back is not None:
            self.say(
                f"O {position - 1}º está a {front:.1f} segundos à frente e o {position + 1}º a {back:.1f} atrás."
            )
        elif front is not None:
            self.say(f"O {position - 1}º está a {front:.1f} segundos à frente.")
        elif back is not None:
            self.say(f"O {position + 1}º está a {back:.1f} segundos atrás.")
