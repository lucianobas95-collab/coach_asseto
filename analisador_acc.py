import csv
import glob
import os
from collections import defaultdict

def encontrar_ultimo_csv():
    pastas = [
        os.path.join("dist", "voltas"),
        "voltas",
    ]
    arquivos = []
    for p in pastas:
        arquivos.extend(glob.glob(os.path.join(p, "sessao_*.csv")))
    if not arquivos:
        return None
    return max(arquivos, key=os.path.getmtime)

def formatar_tempo(ms):
    if ms <= 0:
        return "--:--.---"
    minutos = int(ms // 60000)
    segundos = (ms % 60000) / 1000
    return f"{minutos}:{segundos:06.3f}"

def carregar_voltas(caminho_csv):
    voltas = defaultdict(list)
    with open(caminho_csv, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter=";")
        for linha in reader:
            try:
                volta = int(linha["volta"])
                pos = float(linha["posicao_pista_0_1"])
                tempo_ms = int(linha["tempo_volta_ms"])
                vel = float(linha["velocidade_kmh"])
                acel = float(linha["acelerador"])
                freio = float(linha["freio"])
                tc = float(linha["tc_ativo"])
                abs_v = float(linha["abs_ativo"])
                p_fl = float(linha["pressao_fl"])
                p_fr = float(linha["pressao_fr"])
                p_rl = float(linha["pressao_rl"])
                p_rr = float(linha["pressao_rr"])
                voltas[volta].append({
                    "pos": pos, "tempo_ms": tempo_ms, "vel": vel,
                    "acel": acel, "freio": freio, "tc": tc, "abs": abs_v,
                    "p": (p_fl, p_fr, p_rl, p_rr)
                })
            except (ValueError, KeyError):
                continue
    return voltas

def tempo_real_volta(dados):
    # Pega o maior tempo válido registrado perto do fim da volta (pos >= 0.85)
    # para evitar pegar o tempo acumulado de outra volta
    if not dados:
        return 0
    return max(d["tempo_ms"] for d in dados if d["tempo_ms"] > 0)

def analisar_trechos(dados_volta, n_trechos=10):
    # Ordena pela posição na pista para evitar saltos de cronômetro
    ordenado = sorted(dados_volta, key=lambda x: x["pos"])
    trechos = [[] for _ in range(n_trechos)]
    for d in ordenado:
        idx = min(int(d["pos"] * n_trechos), n_trechos - 1)
        trechos[idx].append(d)

    resumo = []
    for i, t in enumerate(trechos):
        if len(t) < 2:
            resumo.append(None)
            continue

        # Calcula a diferença real entre o último e o primeiro ponto do trecho
        # ignorando eventuais saltos estranhos do cronômetro (ex.: > 20 s num trecho de 10%)
        deltas = []
        for a, b in zip(t, t[1:]):
            dt = b["tempo_ms"] - a["tempo_ms"]
            if 0 <= dt <= 5000:
                deltas.append(dt)
        tempo_trecho = sum(deltas)

        vel_media = sum(x["vel"] for x in t) / len(t)
        freio_medio = sum(x["freio"] for x in t) / len(t)
        acel_medio = sum(x["acel"] for x in t) / len(t)
        resumo.append({
            "trecho": i + 1,
            "inicio_pct": i * (100 // n_trechos),
            "fim_pct": (i + 1) * (100 // n_trechos),
            "tempo_ms": tempo_trecho,
            "vel_media": vel_media,
            "freio_medio": freio_medio,
            "acel_medio": acel_medio,
        })
    return resumo

def main():
    arquivo = encontrar_ultimo_csv()
    if not arquivo:
        print("Nenhum arquivo CSV encontrado na pasta 'voltas'.")
        return

    print(f"Analisando sessão: {arquivo}\n")
    voltas = carregar_voltas(arquivo)

    voltas_validas = {}
    for num, dados in voltas.items():
        if len(dados) < 50:
            continue
        pos_min = min(d["pos"] for d in dados)
        pos_max = max(d["pos"] for d in dados)
        if pos_min <= 0.15 and pos_max >= 0.85:
            tempo_total = tempo_real_volta(dados)
            voltas_validas[num] = (tempo_total, dados)

    if not voltas_validas:
        print("Ainda não há voltas completas suficientes nesse CSV.")
        print("Dica: dê pelo menos 2 voltas completas na pista antes de encerrar o gravador.")
        return

    print("=== RESUMO DAS VOLTAS ===")
    for num, (tempo, _) in sorted(voltas_validas.items()):
        print(f"  Volta {num}: {formatar_tempo(tempo)}")

    melhor_num = min(voltas_validas, key=lambda n: voltas_validas[n][0])
    melhor_tempo, melhor_dados = voltas_validas[melhor_num]
    print(f"\n>> Melhor volta: Volta {melhor_num} ({formatar_tempo(melhor_tempo)})")

    p_fl = sum(d["p"][0] for d in melhor_dados) / len(melhor_dados)
    p_fr = sum(d["p"][1] for d in melhor_dados) / len(melhor_dados)
    p_rl = sum(d["p"][2] for d in melhor_dados) / len(melhor_dados)
    p_rr = sum(d["p"][3] for d in melhor_dados) / len(melhor_dados)
    print("\n=== PRESSÃO MÉDIA DOS PNEUS (Melhor Volta) ===")
    print(f"  Diant. Esq (FL): {p_fl:.2f} psi | Diant. Dir (FR): {p_fr:.2f} psi")
    print(f"  Tras.  Esq (RL): {p_rl:.2f} psi | Tras.  Dir (RR): {p_rr:.2f} psi")

    if len(voltas_validas) < 2:
        print("\nGrave pelo menos 2 voltas completas para ver a comparação trecho a trecho!")
        return

    ref_trechos = analisar_trechos(melhor_dados)
    outras = [n for n in sorted(voltas_validas) if n != melhor_num]
    comparar_num = min(outras, key=lambda n: voltas_validas[n][0])
    comp_tempo, comp_dados = voltas_validas[comparar_num]
    comp_trechos = analisar_trechos(comp_dados)

    print(f"\n=== ONDE VOCÊ GANHOU/PERDEU TEMPO (Volta {comparar_num} vs Melhor Volta {melhor_num}) ===")
    print(f"{'Trecho':<14} {'Diff Tempo':>12} {'Vel Média':>14} {'Freio':>10} {'Acelerador':>12}")
    print("-" * 66)

    for r, c in zip(ref_trechos, comp_trechos):
        if r is None or c is None:
            continue
        diff_s = (c["tempo_ms"] - r["tempo_ms"]) / 1000
        diff_vel = c["vel_media"] - r["vel_media"]
        faixa = f"{r['inicio_pct']:02d}-{r['fim_pct']:02d}%"
        sinal = "+" if diff_s >= 0 else ""
        print(f"{faixa:<14} {sinal}{diff_s:6.3f} s    {diff_vel:+6.1f} km/h   {c['freio_medio']:5.1f}%     {c['acel_medio']:5.1f}%")

if __name__ == "__main__":
    main()