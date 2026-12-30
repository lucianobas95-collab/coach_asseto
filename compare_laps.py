"""Compare the fastest complete laps in the console."""

from acc_coach.telemetry_analysis import WHEELS, LapAnalysis, analyze_segments, format_lap_time
from acc_coach.telemetry_csv import read_lap_samples, read_latest_session


def main():
    samples, path = read_latest_session(read=read_lap_samples)
    if not path:
        print("Nenhum arquivo CSV encontrado na pasta 'laps'.")
        return

    print(f"Analisando sessão: {path}\n")
    analysis = LapAnalysis(samples, minimum_samples=50)
    valid_laps = analysis.times
    if not valid_laps:
        print("Ainda não há voltas completas suficientes nesse CSV.")
        print("Dica: dê pelo menos 2 voltas completas na pista antes de encerrar o gravador.")
        return

    print("=== RESUMO DAS VOLTAS ===")
    for lap_number, time_ms in valid_laps.items():
        print(f"  Volta {lap_number}: {format_lap_time(time_ms)}")

    ranked_laps = sorted(valid_laps, key=valid_laps.get)
    best_lap = ranked_laps[0]
    best_time = valid_laps[best_lap]
    best_samples = analysis.complete[best_lap]
    print(f"\n>> Melhor volta: Volta {best_lap} ({format_lap_time(best_time)})")

    pressure_fl, pressure_fr, pressure_rl, pressure_rr = (
        sum(sample[key] for sample in best_samples) / len(best_samples) for _, key, _ in WHEELS
    )
    print("\n=== PRESSÃO MÉDIA DOS PNEUS (Melhor Volta) ===")
    print(f"  Diant. Esq (FL): {pressure_fl:.2f} psi | Diant. Dir (FR): {pressure_fr:.2f} psi")
    print(f"  Tras.  Esq (RL): {pressure_rl:.2f} psi | Tras.  Dir (RR): {pressure_rr:.2f} psi")

    if len(valid_laps) < 2:
        print("\nGrave pelo menos 2 voltas completas para ver a comparação trecho a trecho!")
        return

    reference_segments = analyze_segments(best_samples)
    comparison_lap = ranked_laps[1]
    comparison_segments = analyze_segments(analysis.complete[comparison_lap])

    print(f"\n=== ONDE VOCÊ GANHOU/PERDEU TEMPO (Volta {comparison_lap} vs Melhor Volta {best_lap}) ===")
    print(f"{'Trecho':<14} {'Diff Tempo':>12} {'Vel Média':>14} {'Freio':>10} {'Acelerador':>12}")
    print("-" * 66)

    for reference, compared in zip(reference_segments, comparison_segments):
        if reference is None or compared is None:
            continue
        diff_s = (compared["time_ms"] - reference["time_ms"]) / 1000
        speed_delta = compared["average_speed"] - reference["average_speed"]
        segment_range = f"{reference['start_pct']:02d}-{reference['end_pct']:02d}%"
        sign = "+" if diff_s >= 0 else ""
        print(
            f"{segment_range:<14} {sign}{diff_s:6.3f} s    {speed_delta:+6.1f} km/h   {compared['average_brake']:5.1f}%     {compared['average_throttle']:5.1f}%"
        )


if __name__ == "__main__":
    main()
