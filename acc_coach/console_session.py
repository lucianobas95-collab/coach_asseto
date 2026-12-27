"""Coordinate the three console modes."""

import time
from threading import Event

from .app_paths import lap_directory
from .driving_coach import CONNECTED_MESSAGE, START_MESSAGE, DrivingCoach
from .shared_memory import TelemetryFrame, poll_telemetry
from .speech import SpeechService
from .telemetry_csv import FLUSH_EVERY, TelemetryRecorder


class ConsoleSession:
    def __init__(self, voice=None, recorder=None):
        self.voice = voice
        self.recorder = recorder
        self.coach = DrivingCoach(voice.say) if voice else None
        self.track = ""
        self.session = -1

    def connection(self, connected):
        if connected:
            suffix = "" if self.coach else " Aguardando você entrar na pista..."
            print(f"\nConectado ao ACC!{suffix}")
            if self.voice:
                self.voice.say(CONNECTED_MESSAGE)
            return
        print("\rAguardando o ACC abrir e carregar a pista...", end="")
        if self.coach:
            self.track, self.session = "", -1
            self.coach.reset_lap()
            if self.recorder:
                self.recorder.close()
        elif self.recorder:
            self.recorder.reset_packets()

    def _select_session(self, frame):
        track = frame.static.track.strip()
        graphics = frame.graphics
        changed = self.session != -1 and graphics.session != self.session
        restarted = self.coach.last_lap > 0 and graphics.completed_laps == 0
        if not track:
            return
        if track == self.track:
            if not changed and not restarted:
                return
            if self.recorder is None:
                self.session = graphics.session
                self.coach.reset_lap()
                return
        self.track, self.session = track, graphics.session
        self.coach.start_track(track)
        if self.recorder:
            self.recorder.start(track)
            print(f"\nNova sessão detectada! Pista: {track} | CSV: {self.recorder.path.name}")
            self.voice.say(f"Nova sessão em {track.replace('_', ' ')}.")
        else:
            print(f"\nPista detectada: {track} ({frame.static.car_model.strip()})")
            self.voice.say(f"Pista carregada: {track.replace('_', ' ')}.")

    def process(self, frame: TelemetryFrame):
        if self.coach:
            if frame.graphics.session < 0:
                return
            self._select_session(frame)
            if self.recorder and not self.track:
                return
        if self.recorder and self.recorder.record(frame) and self.recorder.count % FLUSH_EVERY == 0:
            graphics = frame.graphics
            prefix = f"[{self.track}] " if self.track else ""
            print(
                f"\r{prefix}Volta {graphics.completed_laps + 1} | {graphics.current_lap_time} | "
                f"Pos: {graphics.track_position * 100:5.1f}% | Registros: {self.recorder.count}",
                end="",
            )
        if self.coach:
            self.coach.process(frame, time.monotonic())


def run_console(*, record=True, speak=True):
    folder = lap_directory()
    recorder = TelemetryRecorder(folder) if record else None
    voice = SpeechService() if speak else None
    session = ConsoleSession(voice, recorder)
    try:
        if voice and recorder:
            print("=== ACC COACH + GRAVADOR (SESSÃO AUTOMÁTICA) ===")
            print(f"Pasta de logs: {folder}")
            print("Pode deixar aberto antes do jogo. Cada pista ou nova sessão cria um CSV novo!")
            print("Feche a janela ou aperte Ctrl+C para sair.\n")
        elif voice:
            print("=== ACC COACH POR VOZ INICIADO ===")
            print("Aguardando o ACC abrir... (Pressione Ctrl+C para sair)\n")
        else:
            recorder.start()
            print(f"Arquivo de saída: {recorder.path}")
            print("Agora é seguro abrir antes do jogo; a conexão acontece quando o ACC criar os dados.")
            print("Pressione Ctrl+C para parar e salvar.\n")
        if voice:
            voice.say(START_MESSAGE)
        poll_telemetry(
            Event(),
            session.process,
            session.connection,
            include_static=speak,
            interval=0.05 if record else 0.1,
        )
    except KeyboardInterrupt:
        if recorder:
            suffix = "." if voice else f" em {recorder.path}"
            print(f"\n\nSessão encerrada! {recorder.count} registros salvos{suffix}")
        else:
            print("\nEncerrando Coach por Voz...")
    finally:
        if voice:
            voice.stop()
        if recorder:
            recorder.close()
