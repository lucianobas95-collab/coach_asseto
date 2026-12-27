"""ACC Coach desktop interface."""

import queue
import threading
import tkinter as tk
from datetime import datetime
from tkinter import scrolledtext

from acc_coach.app_paths import lap_directory
from acc_coach.driving_coach import CONNECTED_MESSAGE, START_MESSAGE
from acc_coach.lap_chart import show_lap_chart
from acc_coach.pit_report import PitReport, prepare_pit_report
from acc_coach.race_broadcast import RaceStandings, listen_for_updates
from acc_coach.race_weekend import DashboardState, RaceWeekend
from acc_coach.reference_store import ReferenceStore
from acc_coach.shared_memory import poll_telemetry
from acc_coach.speech import SpeechService
from acc_coach.telemetry_analysis import PRESSURE_RANGE, TEMP_RANGE, format_lap_time
from acc_coach.telemetry_csv import TelemetryRecorder


def _reading_color(value, limits):
    if value < limits[0]:
        return "#448AFF"
    if value > limits[1]:
        return "#FF5252"
    return "#00E676"


class CoachApp:
    def __init__(self, root):
        self.root = root
        self.root.title("ACC Coach & Engenheiro v1.1")
        self.root.geometry("560x625")
        self.root.configure(bg="#121212")
        self.root.resizable(False, False)
        self.voice_enabled = tk.BooleanVar(value=True)
        self.voice = SpeechService(capacity=3, log=None)
        self.stop = None
        self.telemetry_thread = None
        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        header = tk.Frame(self.root, bg="#1E1E1E", padx=15, pady=12)
        header.pack(fill="x", padx=12, pady=(12, 8))

        tk.Label(
            header, text="ACC COACH v1.1", font=("Segoe UI", 16, "bold"), fg="#FFFFFF", bg="#1E1E1E"
        ).pack(anchor="w")
        self.status_label = tk.Label(
            header, text="Parado • Clique em Iniciar", font=("Segoe UI", 10), fg="#AAAAAA", bg="#1E1E1E"
        )
        self.status_label.pack(anchor="w", pady=(2, 0))
        self.session_label = tk.Label(
            header,
            text="Pista: --   |   Pos: --   |   Volta: --   |   Tempo: --:--.---",
            font=("Consolas", 10),
            fg="#00E5FF",
            bg="#1E1E1E",
        )
        self.session_label.pack(anchor="w", pady=(6, 0))
        self.gap_label = tk.Label(
            header,
            text="Gap Frente: --   |   Gap Atras: --   |   Ref: --:--.---",
            font=("Consolas", 10),
            fg="#FFD600",
            bg="#1E1E1E",
        )
        self.gap_label.pack(anchor="w", pady=(2, 0))

        controls = tk.Frame(self.root, bg="#121212")
        controls.pack(fill="x", padx=12, pady=6)

        self.start_button = tk.Button(
            controls,
            text="INICIAR COACH",
            font=("Segoe UI", 10, "bold"),
            bg="#00C853",
            fg="#121212",
            activebackground="#00E676",
            relief="flat",
            padx=14,
            pady=8,
            command=self.toggle_coach,
            cursor="hand2",
        )
        self.start_button.pack(side="left", expand=True, fill="x", padx=(0, 6))

        report_button = tk.Button(
            controls,
            text="ABRIR ENGENHEIRO (BOX)",
            font=("Segoe UI", 10, "bold"),
            bg="#2979FF",
            fg="#FFFFFF",
            activebackground="#448AFF",
            relief="flat",
            padx=14,
            pady=8,
            command=self.open_pit_report,
            cursor="hand2",
        )
        report_button.pack(side="left", expand=True, fill="x", padx=(6, 0))

        voice_checkbox = tk.Checkbutton(
            self.root,
            text="Voz do Coach ativada",
            variable=self.voice_enabled,
            font=("Segoe UI", 9),
            fg="#DDDDDD",
            bg="#121212",
            selectcolor="#1E1E1E",
            activebackground="#121212",
            activeforeground="#FFFFFF",
        )
        voice_checkbox.pack(anchor="w", padx=14, pady=(2, 6))

        tyre_frame = tk.Frame(self.root, bg="#121212")
        tyre_frame.pack(fill="x", padx=12, pady=4)

        self.tyre_cards = []
        tyre_names = [
            ("FL • Diant. Esq", 0, 0),
            ("FR • Diant. Dir", 0, 1),
            ("RL • Tras. Esq", 1, 0),
            ("RR • Tras. Dir", 1, 1),
        ]
        for title, row, column in tyre_names:
            card = tk.Frame(
                tyre_frame,
                bg="#1E1E1E",
                padx=12,
                pady=10,
                highlightbackground="#333333",
                highlightthickness=1,
            )
            card.grid(row=row, column=column, sticky="nsew", padx=4, pady=4)
            tyre_frame.columnconfigure(column, weight=1)
            tk.Label(card, text=title, font=("Segoe UI", 9, "bold"), fg="#BBBBBB", bg="#1E1E1E").pack(
                anchor="w"
            )
            pressure_label = tk.Label(
                card, text="--.-- psi", font=("Consolas", 15, "bold"), fg="#FFFFFF", bg="#1E1E1E"
            )
            pressure_label.pack(anchor="w", pady=(2, 0))
            temperature_label = tk.Label(
                card, text="--.- °C", font=("Consolas", 10), fg="#AAAAAA", bg="#1E1E1E"
            )
            temperature_label.pack(anchor="w")
            self.tyre_cards.append((pressure_label, temperature_label))

        tk.Label(
            self.root, text="Mensagens do Coach", font=("Segoe UI", 9, "bold"), fg="#AAAAAA", bg="#121212"
        ).pack(anchor="w", padx=14, pady=(8, 2))
        self.log_text = scrolledtext.ScrolledText(
            self.root,
            height=9,
            bg="#1A1A1A",
            fg="#E0E0E0",
            font=("Consolas", 9),
            relief="flat",
            state="disabled",
        )
        self.log_text.pack(fill="both", expand=True, padx=12, pady=(0, 12))

    def log(self, message):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"[{timestamp}] {message}\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def speak(self, text):
        self.log(f"COACH: {text}")
        if self.voice_enabled.get():
            self.voice.say(text)

    def _set_connection_status(self, connected):
        if connected:
            self.status_label.configure(text="Conectado ao ACC", fg="#00E676")
            self.speak(CONNECTED_MESSAGE)
        else:
            self.status_label.configure(text="Aguardando o ACC abrir...", fg="#FFD600")

    def _update_dashboard(self, view: DashboardState):
        graphics = view.frame.graphics
        physics = view.frame.physics
        front, back = (f"{gap:.1f}s" if gap is not None else "--" for gap in view.gaps)
        self.session_label.configure(
            text=(
                f"Pista: {view.track or '--'}   |   Pos: {graphics.position or '--'}   |   "
                f"Volta: {graphics.completed_laps + 1}   |   {graphics.current_lap_time}"
            )
        )
        self.gap_label.configure(
            text=(
                f"Gap Frente: {front}   |   Gap Atras: {back}   |   Ref: {format_lap_time(view.reference_ms)}"
            )
        )
        for (pressure_label, temperature_label), psi, temperature in zip(
            self.tyre_cards, physics.tyre_pressures, physics.tyre_core_temperature
        ):
            pressure_label.configure(text=f"{psi:.2f} psi", fg=_reading_color(psi, PRESSURE_RANGE))
            temperature_label.configure(
                text=f"{temperature:.1f} °C", fg=_reading_color(temperature, TEMP_RANGE)
            )

    def toggle_coach(self):
        if self.stop is not None:
            self._stop_coach()
            return
        self.start_button.configure(
            text="PARAR COACH", bg="#D50000", fg="#FFFFFF", activebackground="#FF1744"
        )
        self._set_connection_status(False)
        self.speak(START_MESSAGE)
        self.stop = threading.Event()
        events = queue.SimpleQueue()
        standings = RaceStandings()
        self.telemetry_thread = threading.Thread(
            target=self._run_telemetry, args=(self.stop, standings, events), daemon=True
        )
        self.telemetry_thread.start()
        threading.Thread(target=listen_for_updates, args=(self.stop, standings.update), daemon=True).start()
        self._process_events(self.stop, events)

    def _process_events(self, stop, events):
        # Only the main thread may access Tk widgets and variables.
        while self.stop is stop:
            try:
                callback, value = events.get_nowait()
            except queue.Empty:
                self.root.after(40, self._process_events, stop, events)
                return
            callback(value)

    def _run_telemetry(self, stop, standings, events):
        weekend = RaceWeekend(
            TelemetryRecorder(lap_directory(), weekend=True),
            ReferenceStore(),
            standings,
            say=lambda text: events.put((self.speak, text)),
            log=lambda text: events.put((self.log, text)),
            display=lambda view: events.put((self._update_dashboard, view)),
        )

        def connection(connected):
            if not connected:
                weekend.disconnect()
            events.put((self._set_connection_status, connected))

        try:
            try:
                poll_telemetry(stop, weekend.process, connection, retry=1.0, on_error=weekend.log)
            finally:
                weekend.disconnect()
        except (OSError, ValueError) as error:
            events.put((self._on_telemetry_error, str(error)))

    def _on_telemetry_error(self, message):
        self.log(f"Erro na telemetria: {message}")
        self._stop_coach()

    def _stop_coach(self):
        if self.stop is None:
            return
        self.stop.set()
        self.telemetry_thread.join()
        self.stop = None
        self.start_button.configure(
            text="INICIAR COACH", bg="#00C853", fg="#121212", activebackground="#00E676"
        )
        self.status_label.configure(text="Parado • Clique em Iniciar", fg="#AAAAAA")
        self.log("Sessão encerrada.")

    def open_lap_chart(self, report: PitReport):
        if report.comparison is None:
            self.log("Complete pelo menos 1 volta valida para ver o grafico.")
            return
        show_lap_chart(self.root, report.track, report.comparison)

    def open_pit_report(self):
        report = prepare_pit_report()
        window = tk.Toplevel(self.root)
        window.title("Engenheiro de Pista v1.1 - Relatório de Box")
        window.geometry("660x700")
        window.configure(bg="#121212")

        toolbar = tk.Frame(window, bg="#121212")
        toolbar.pack(fill="x", padx=12, pady=(10, 0))
        tk.Button(
            toolbar,
            text="VER GRAFICO (MELHOR vs ULTIMA)",
            font=("Segoe UI", 9, "bold"),
            bg="#00C853",
            fg="#121212",
            activebackground="#00E676",
            relief="flat",
            padx=12,
            pady=6,
            command=lambda: self.open_lap_chart(report),
            cursor="hand2",
        ).pack(side="left")

        report_text = scrolledtext.ScrolledText(
            window, bg="#1A1A1A", fg="#E0E0E0", font=("Consolas", 10), relief="flat", padx=10, pady=10
        )
        report_text.pack(fill="both", expand=True, padx=12, pady=10)
        report_text.insert("end", report.text)
        report_text.configure(state="disabled")

    def _on_close(self):
        self._stop_coach()
        self.voice.stop()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = CoachApp(root)
    root.mainloop()
