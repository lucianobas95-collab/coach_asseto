"""Prepare the pit report and chart data independently of Tkinter."""

import os
from collections import defaultdict
from dataclasses import dataclass
from statistics import median

from .reference_store import ReferenceStore
from .telemetry_analysis import (
    LapAnalysis,
    LapComparison,
    electronics_summary,
    format_lap_time,
    tyre_report,
)
from .telemetry_csv import read_latest_session, track_from_filename
from .track_segments import safe_track_name, segment_index, segment_names, valid_segment_duration


@dataclass(frozen=True)
class PitReport:
    text: str
    track: str
    comparison: LapComparison | None


def prepare_pit_report():
    samples, path = read_latest_session(include_weekends=True)
    if not path:
        return PitReport("Nenhum arquivo CSV encontrado.\nCorra pelo menos 2 voltas primeiro!", "", None)
    # Keep the chart tied to this recording even if a new one starts.
    analysis = LapAnalysis(samples)
    return render_pit_report(analysis, path, ReferenceStore().history())


def render_pit_report(analysis, csv_path, history):
    track = track_from_filename(csv_path)
    if not analysis.laps:
        return PitReport("Nenhum CSV com voltas em ritmo de corrida foi encontrado.", track, None)

    warm_samples = analysis.warm_samples(skip=2)
    lap_times = list(analysis.times.values())
    best_lap_ms = min(lap_times, default=0)
    best_lap_time = format_lap_time(best_lap_ms)
    sample_count = len(warm_samples)

    lines = [
        "=" * 62,
        "   ENGENHEIRO DE PISTA ACC v1.1 - RELATORIO DE BOX",
        "=" * 62,
        f"Arquivo   : {os.path.basename(csv_path)}",
        f"Voltas    : {len(analysis.laps)} total | Analisadas (quentes): {warm_samples[0]['lap']}-{warm_samples[-1]['lap']}",
        f"Melhor    : {best_lap_time}  ({sample_count} amostras >= 80 km/h)",
        "",
        "1. PRESSAO DOS PNEUS (Mediana quente | Alvo: 26.5 psi)",
        "-" * 62,
    ]
    pressures, temperatures, actions = tyre_report(warm_samples, compact=True)
    lines.extend(pressures)
    lines += ["", "2. TEMPERATURA INTERNA (Mediana | Alvo: 75 - 95 C)", "-" * 62]
    lines.extend(temperatures)
    tc_pct, abs_pct, max_speed = electronics_summary(warm_samples)
    lines += [
        "",
        "3. ELETRONICA E VELOCIDADE",
        "-" * 62,
        f"Velocidade maxima : {max_speed:.1f} km/h",
        f"TC atuando        : {tc_pct:.1f}%",
        f"ABS atuando       : {abs_pct:.1f}%",
    ]
    lines.extend(_fuel_section(analysis, best_lap_ms))
    lines.extend(_pace_section(lap_times, best_lap_ms))
    lines.extend(_segment_section(analysis, track))
    lines.extend(_history_section(track, history))
    lines.extend(_balance_section(warm_samples, actions))
    lines += [
        "",
        "=" * 62,
        "              RESUMO - O QUE FAZER NO BOX",
        "=" * 62,
    ]
    if not actions:
        lines.append("Tudo dentro da janela ideal!")
    else:
        for i, action in enumerate(actions, 1):
            lines.append(f" {i}. {action}")
    return PitReport("\n".join(lines), track, analysis.comparison())


def _fuel_section(analysis, best_lap_ms):
    lines = ["", "4. COMBUSTIVEL E ESTRATEGIA", "-" * 62]
    fuel_usage = []
    for lap in analysis.complete.values():
        first = last = None
        count = 0
        for sample in lap:
            fuel = sample["fuel"]
            if fuel is None or fuel <= 0:
                continue
            if first is None:
                first = fuel
            last = fuel
            count += 1
        if count >= 10 and 0.8 <= first - last <= 8.0:
            fuel_usage.append(first - last)

    if fuel_usage:
        liters_per_lap = median(fuel_usage)
        lap_seconds = best_lap_ms / 1000.0
        total = len(fuel_usage)
        unit = "volta" if total == 1 else "voltas"
        lines.append(f"Consumo mediano    : {liters_per_lap:.2f} L/volta ({total} {unit})")
        for duration_minutes in (15, 20, 30):
            laps_needed = int((duration_minutes * 60) // lap_seconds) + 1
            required_liters = round(laps_needed * liters_per_lap)
            safe_liters = round((laps_needed + 1) * liters_per_lap)
            lines.append(
                f"Corrida {duration_minutes:2d} min     : ~{laps_needed:2d} voltas -> {required_liters:2d} L (seguro: {safe_liters:2d} L)"
            )
    elif not analysis.times:
        lines.append("Complete uma volta valida para medir o consumo.")
    else:
        lines.append("Sem dados de combustivel suficientes para medir L/volta.")
    return lines


def _pace_section(lap_times, best_lap_ms):
    lines = ["", "5. CONSISTENCIA E QUEDA DE RITMO", "-" * 62]
    if len(lap_times) >= 2:
        average_ms = sum(lap_times) / len(lap_times)
        slowest_ms = max(lap_times)
        spread_s = (slowest_ms - best_lap_ms) / 1000.0
        average_delta_s = (average_ms - best_lap_ms) / 1000.0
        lines.append(f"Media das voltas   : {format_lap_time(average_ms)} ({len(lap_times)} voltas)")
        lines.append(f"Desvio da melhor   : +{average_delta_s:.2f}s | Oscilacao (max-min): {spread_s:.2f}s")

        if len(lap_times) >= 4:
            midpoint = len(lap_times) // 2
            first_half_ms = sum(lap_times[:midpoint]) / midpoint
            second_half_ms = sum(lap_times[midpoint:]) / (len(lap_times) - midpoint)
            pace_change_s = (second_half_ms - first_half_ms) / 1000.0
            if pace_change_s >= 0.35:
                lines.append(f"Ritmo (1a vs 2a)   : QUEDA de +{pace_change_s:.2f}s na parte final")
            elif pace_change_s <= -0.35:
                lines.append(f"Ritmo (1a vs 2a)   : MELHORA de {pace_change_s:.2f}s na parte final")
            else:
                lines.append(f"Ritmo (1a vs 2a)   : ESTAVEL ({pace_change_s:+.2f}s)")
    else:
        lines.append("Complete pelo menos 2 voltas validas para medir ritmo.")
    return lines


def _segment_section(analysis, track):
    lines = []
    segment_labels = segment_names(track)
    segment_times = defaultdict(list)
    for lap in analysis.complete.values():
        time_bounds = {}
        for sample in lap:
            if "track_position" not in sample:
                continue
            segment_id = segment_index(sample["track_position"])
            time_ms = sample["time_ms"]
            if segment_id not in time_bounds:
                time_bounds[segment_id] = [time_ms, time_ms]
            else:
                bounds = time_bounds[segment_id]
                if time_ms < bounds[0]:
                    bounds[0] = time_ms
                elif time_ms > bounds[1]:
                    bounds[1] = time_ms
        for segment_id, (start, end) in time_bounds.items():
            if valid_segment_duration(end - start):
                segment_times[segment_id].append(end - start)

    segment_variation = []
    for segment_id, durations in segment_times.items():
        if len(durations) >= 2:
            variation_s = (max(durations) - min(durations)) / 1000.0
            segment_variation.append((variation_s, segment_labels[segment_id], len(durations)))

    if segment_variation:
        segment_variation.sort(key=lambda entry: entry[0], reverse=True)
        lines.append("Trechos mais inconstantes:")
        for variation_s, segment_name, lap_count in segment_variation[:3]:
            lines.append(f"  - {segment_name:<22}: variou {variation_s:.2f}s ({lap_count} voltas)")
    return lines


def _history_section(track, history):
    lines = ["", f"6. HISTORICO DE EVOLUCAO ({(track or 'pista').upper()})", "-" * 62]
    entries = history.get(safe_track_name(track), [])
    if entries:
        record_ms = min(item["best_lap_ms"] for item in entries)
        for item in entries[-8:]:
            lap_ms = item["best_lap_ms"]
            diff_s = (lap_ms - record_ms) / 1000.0
            tag = "RECORDE" if lap_ms == record_ms else f"+{diff_s:.3f}s"
            car_label = str(item.get("car", "GT3"))[:18]
            lines.append(
                f"  {item.get('date', '--')} | {car_label:<18} | {item.get('best_lap_time', '--')} ({tag})"
            )
    else:
        lines.append("Sem historico salvo para esta pista ainda.")
        lines.append("Complete uma volta valida na v1.1 para iniciar.")
    return lines


def _describe_corner_phase(samples, title, insufficient, understeer, oversteer, actions):
    if len(samples) < 5:
        return f"{title} : poucas amostras de {insufficient}"

    def average_slip(left, right):
        return sum((abs(sample[left]) + abs(sample[right])) / 2 for sample in samples) / len(samples)

    front = average_slip("slip_fl", "slip_fr")
    rear = average_slip("slip_rl", "slip_rr")
    difference = front - rear
    if difference >= 0.15:
        status = "SUBESTERCO"
        actions.append(understeer)
    elif difference <= -0.15:
        status = "SOBRESTERCO"
        actions.append(oversteer)
    else:
        status = "EQUILIBRADO"
    return f"{title} : {status} (frente {front:.2f} vs tras {rear:.2f})"


def _balance_section(warm_samples, actions):
    lines = ["", "7. EQUILIBRIO DO CARRO (SUBESTERCO / SOBRESTERCO)", "-" * 62]
    slip_samples = [
        sample
        for sample in warm_samples
        if sample["slip_fl"] is not None
        and sample["slip_fr"] is not None
        and sample["slip_rl"] is not None
        and sample["slip_rr"] is not None
        and abs(sample["steer"]) >= 0.08
    ]
    if len(slip_samples) >= 15:
        corner_entry = [sample for sample in slip_samples if sample["brake"] >= 10.0]
        corner_exit = [sample for sample in slip_samples if sample["gas"] >= 25.0 and sample["brake"] < 5.0]
        lines.append(
            _describe_corner_phase(
                corner_entry,
                "Entrada/Frenagem",
                "curva freada",
                "Entrada: baixar balanco de freio (-0.5%) ou amolecer barra diant.",
                "Entrada: subir balanco de freio (+0.5%) para estabilizar traseira",
                actions,
            )
        )
        lines.append(
            _describe_corner_phase(
                corner_exit,
                "Saida/Tracao    ",
                "tracao em curva",
                "Saida: diminuir asa traseira (-1) ou amolecer barra diant.",
                "Saida: subir TC1 (+1) ou amolecer barra traseira",
                actions,
            )
        )
    else:
        lines.append("Sem dados de wheelSlip neste CSV ainda.")
        lines.append("Corra a partir da v1.1 Passo 4 para diagnosticar.")
    return lines
