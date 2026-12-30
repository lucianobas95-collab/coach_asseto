"""Plot speed and pedal inputs for the laps selected in the pit report."""

import tkinter as tk

from .telemetry_analysis import LapComparison, format_lap_time

LEFT, RIGHT = 52, 776


def _x(position):
    return LEFT + max(0.0, min(1.0, position)) * (RIGHT - LEFT)


def _panel(canvas, top, bottom, title, limit):
    canvas.create_text(LEFT, top - 10, text=title, anchor="w", fill="#DDDDDD", font=("Consolas", 9, "bold"))
    canvas.create_rectangle(LEFT, top, RIGHT, bottom, outline="#333333")
    for fraction in (0, 0.5, 1):
        y = bottom - fraction * (bottom - top)
        canvas.create_line(LEFT, y, RIGHT, y, fill="#2A2A2A")
        canvas.create_text(
            LEFT - 6, y, text=str(int(limit * fraction)), anchor="e", fill="#888888", font=("Consolas", 8)
        )


def _plot(canvas, x_values, values, top, bottom, limit, color, dashed=False):
    if len(x_values) < 2:
        return
    scale = (bottom - top) / limit
    points = [
        (x, bottom - max(0.0, min(limit, value)) * scale) for x, value in zip(x_values, values, strict=True)
    ]
    canvas.create_line(points, fill=color, width=1.5 if dashed else 2, dash=(4, 2) if dashed else None)


def show_lap_chart(root, track: str, comparison: LapComparison):
    best, other = comparison
    window = tk.Toplevel(root)
    window.title(f"Comparativo de Voltas - {track.upper() or 'PISTA'} (v1.1)")
    window.geometry("820x560")
    window.configure(bg="#121212")

    tk.Label(
        window,
        text=(
            f"Melhor: Volta {best.number} ({format_lap_time(best.time_ms)}) [linha solida]   |   "
            f"Comparada: Volta {other.number} ({format_lap_time(other.time_ms)}) [linha clara]"
        ),
        font=("Consolas", 10, "bold"),
        fg="#FFFFFF",
        bg="#1E1E1E",
        pady=8,
    ).pack(fill="x", padx=12, pady=(10, 6))

    canvas = tk.Canvas(window, bg="#1A1A1A", highlightthickness=1, highlightbackground="#333333")
    canvas.pack(fill="both", expand=True, padx=12, pady=(0, 12))
    best_x = [_x(position) for position in best.positions]
    other_x = [_x(position) for position in other.positions] if other.number != best.number else []
    speed_limit = max(max(best.speed), max(other.speed), 200.0)
    panels = (
        (28, 175, "VELOCIDADE (km/h)", speed_limit, best.speed, other.speed, "#00E5FF", "#80D8FF"),
        (205, 315, "ACELERADOR (%)", 100, best.gas, other.gas, "#00E676", "#A5D6A7"),
        (345, 455, "FREIO (%)", 100, best.brake, other.brake, "#FF5252", "#FFAB91"),
    )
    for top, bottom, title, limit, reference, compared, solid, light in panels:
        _panel(canvas, top, bottom, title, limit)
        _plot(canvas, best_x, reference, top, bottom, limit, solid)
        if other_x:
            _plot(canvas, other_x, compared, top, bottom, limit, light, dashed=True)

    for pct in range(0, 101, 10):
        canvas.create_text(_x(pct / 100), 470, text=f"{pct}%", fill="#888888", font=("Consolas", 8))
