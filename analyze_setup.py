"""Print setup recommendations using readings from the second lap onward."""

from acc_coach.telemetry_analysis import (
    LapAnalysis,
    electronics_summary,
    format_lap_time,
    tyre_report,
)
from acc_coach.telemetry_csv import read_latest_session


def main():
    print("=" * 64)
    print("          ENGENHEIRO DE PISTA ACC - RELATORIO DE BOX")
    print("=" * 64)

    samples, path = read_latest_session()
    if not path or not samples:
        print("\nNenhum arquivo CSV com voltas gravadas foi encontrado.")
        print("Grave pelo menos 2 voltas com o gravador de console (python record_telemetry.py).")
        return

    print(f"\nArquivo analisado: {path}")
    analysis = LapAnalysis(samples)
    lap_numbers = list(analysis.laps)
    lap_count = len(lap_numbers)
    print(f"Voltas registradas: {lap_count} (Volta {lap_numbers[0]} ate {lap_numbers[-1]})")

    # Include weather data if the CSV provides it.
    if all("air_temperature" in sample and "track_temperature" in sample for sample in samples):
        air_temperature = sum(sample["air_temperature"] for sample in samples) / len(samples)
        track_temperature = sum(sample["track_temperature"] for sample in samples) / len(samples)
        print(f"Clima da sessao  : Ar {air_temperature:.1f} C | Pista {track_temperature:.1f} C")

    warm_samples = analysis.warm_samples(skip=1)
    if lap_count >= 2:
        print("Nota: Ignorando a volta 1 para medir apenas o pneu quente.")
    else:
        print("Nota: Apenas 1 volta encontrada. Para precisao, faca 2 ou 3 voltas.")

    lap_times = analysis.times.values()
    if lap_times:
        best_lap_ms = min(lap_times)
        print(f"Melhor volta (aprox.): {format_lap_time(best_lap_ms)}")

    pressures, temperatures, setup_actions = tyre_report(warm_samples)

    print("\n" + "-" * 64)
    print("1. AJUSTE DE PRESSAO DOS PNEUS (Alvo quente: 26.5 psi)")
    print("-" * 64)
    print(*pressures, sep="\n")

    print("\n" + "-" * 64)
    print("2. TEMPERATURA INTERNA & DUTOS DE FREIO (Alvo: 75 - 95 C)")
    print("-" * 64)
    print(*temperatures, sep="\n")

    print("\n" + "-" * 64)
    print("3. ELETRONICA E VELOCIDADE (TC / ABS)")
    print("-" * 64)
    tc_active_pct, abs_active_pct, max_speed = electronics_summary(warm_samples)

    print(f"Velocidade maxima na sessao : {max_speed:.1f} km/h")
    print(f"TC atuando (tempo total)    : {tc_active_pct:.1f}%")
    if tc_active_pct > 18:
        print("  -> Dica: TC atuando bastante. Se sentir o carro preso nas saidas, baixe 1 ponto no TC1.")
        setup_actions.append("TC1: avaliar baixar 1 ponto (TC atuou demais)")
    elif tc_active_pct < 3:
        print("  -> Dica: TC atuando bem pouco. Se estiver escapando de traseira, suba 1 ponto no TC1.")
    else:
        print("  -> Dica: Uso de TC equilibrado.")

    print(f"ABS atuando (tempo total)   : {abs_active_pct:.1f}%")
    if abs_active_pct > 15:
        print("  -> Dica: ABS atuando muito. Alivie a entrada de freio ou ajuste o balanco de freio.")
        setup_actions.append("Freio: ABS atuando muito (revisar balanco/frenagem)")
    else:
        print("  -> Dica: Uso de ABS normal.")

    print("\n" + "=" * 64)
    print("              RESUMO RAPIDO - O QUE FAZER NO BOX")
    print("=" * 64)
    if not setup_actions:
        print("Tudo dentro da janela ideal! Mantenha o acerto e foque na pista.")
    else:
        for i, item in enumerate(setup_actions, 1):
            print(f" {i}. {item}")
    print("=" * 64)


if __name__ == "__main__":
    main()
