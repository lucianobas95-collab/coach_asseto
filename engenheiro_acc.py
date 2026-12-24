import csv
import glob
import os
from collections import defaultdict

# Faixas ideais para GT3 no ACC (pneus slicks quentes)
PRESSAO_ALVO_MIN = 26.0
PRESSAO_ALVO_MAX = 27.0
PRESSAO_IDEAL_CENTRO = 26.5

TEMP_IDEAL_MIN = 75.0
TEMP_IDEAL_MAX = 95.0


def formatar_tempo(ms):
    if ms <= 0:
        return "--:--.---"
    minutos = int(ms // 60000)
    segundos = (ms % 60000) / 1000
    return f"{minutos}:{segundos:06.3f}"


def carregar_dados(caminho_csv):
    dados = []
    with open(caminho_csv, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter=";")
        for linha in reader:
            try:
                item = {
                    "volta": int(linha["volta"]),
                    "tempo_ms": int(float(linha.get("tempo_volta_ms", 0))),
                    "vel": float(linha["velocidade_kmh"]),
                    "acel": float(linha["acelerador"]),
                    "freio": float(linha["freio"]),
                    "volante": float(linha.get("volante", 0)),
                    "tc": float(linha["tc_ativo"]),
                    "abs": float(linha["abs_ativo"]),
                    "p_fl": float(linha["pressao_fl"]),
                    "p_fr": float(linha["pressao_fr"]),
                    "p_rl": float(linha["pressao_rl"]),
                    "p_rr": float(linha["pressao_rr"]),
                    "t_fl": float(linha["temp_fl"]),
                    "t_fr": float(linha["temp_fr"]),
                    "t_rl": float(linha["temp_rl"]),
                    "t_rr": float(linha["temp_rr"]),
                }
                if "temp_ar" in linha and linha["temp_ar"]:
                    item["temp_ar"] = float(linha["temp_ar"])
                if "temp_pista" in linha and linha["temp_pista"]:
                    item["temp_pista"] = float(linha["temp_pista"])
                dados.append(item)
            except (ValueError, KeyError):
                continue
    return dados


def encontrar_ultimo_csv_valido():
    pastas = [
        os.path.join("dist", "voltas"),
        "voltas",
    ]
    arquivos = []
    for p in pastas:
        arquivos.extend(glob.glob(os.path.join(p, "sessao_*.csv")))
    if not arquivos:
        return None, []

    arquivos.sort(key=os.path.getmtime, reverse=True)
    for arq in arquivos:
        dados = carregar_dados(arq)
        if dados:
            return arq, dados

    return None, []


def diagnostico_pressao(pressao_media):
    diff = PRESSAO_IDEAL_CENTRO - pressao_media
    cliques = round(diff * 10)  # 1 clique no ACC = 0.1 psi

    if pressao_media < PRESSAO_ALVO_MIN:
        return f"BAIXA  -> SUBIR {abs(cliques)} cliques (+{abs(diff):.2f} psi)", f"SUBIR {abs(cliques)} cliques"
    elif pressao_media > PRESSAO_ALVO_MAX:
        return f"ALTA   -> BAIXAR {abs(cliques)} cliques ({diff:.2f} psi)", f"BAIXAR {abs(cliques)} cliques"
    else:
        return "IDEAL  (dentro da janela 26.0 - 27.0 psi)", None


def diagnostico_temp(temp_media):
    if temp_media < TEMP_IDEAL_MIN:
        return "FRIO   (considere fechar 1 ponto do duto de freio)", "frio"
    elif temp_media > TEMP_IDEAL_MAX:
        return "QUENTE (considere abrir 1 ponto do duto de freio)", "quente"
    else:
        return "IDEAL", "ideal"


def main():
    print("=" * 64)
    print("          ENGENHEIRO DE PISTA ACC - RELATORIO DE BOX")
    print("=" * 64)

    caminho, dados = encontrar_ultimo_csv_valido()
    if not caminho or not dados:
        print("\nNenhum arquivo CSV com voltas gravadas foi encontrado.")
        print("Corra pelo menos 2 voltas com o ACC_Coach.exe primeiro!")
        return

    print(f"\nArquivo analisado: {caminho}")
    voltas_unicas = sorted(set(d["volta"] for d in dados))
    total_voltas = len(voltas_unicas)
    print(f"Voltas registradas: {total_voltas} (Volta {voltas_unicas[0]} ate {voltas_unicas[-1]})")

    # Clima (se existir no CSV)
    if "temp_ar" in dados[0] and "temp_pista" in dados[0]:
        ar = sum(d["temp_ar"] for d in dados) / len(dados)
        pista = sum(d["temp_pista"] for d in dados) / len(dados)
        print(f"Clima da sessao  : Ar {ar:.1f} C | Pista {pista:.1f} C")

    # Ignora a primeira volta (pneu frio) se houver 2 ou mais
    if total_voltas >= 2:
        primeira_volta = voltas_unicas[0]
        dados_quentes = [d for d in dados if d["volta"] > primeira_volta]
        print("Nota: Ignorando a volta 1 para medir apenas o pneu quente.")
    else:
        dados_quentes = dados
        print("Nota: Apenas 1 volta encontrada. Para precisao, faca 2 ou 3 voltas.")

    # Tempo das voltas completas (maior tempo_ms de cada volta)
    tempos_por_volta = defaultdict(int)
    for d in dados:
        if d["tempo_ms"] > tempos_por_volta[d["volta"]]:
            tempos_por_volta[d["volta"]] = d["tempo_ms"]

    tempos_validos = [t for v, t in tempos_por_volta.items() if t > 30000]
    if tempos_validos:
        melhor_ms = min(tempos_validos)
        print(f"Melhor volta (aprox.): {formatar_tempo(melhor_ms)}")

    n = len(dados_quentes)
    rodas = [
        ("Dianteiro Esq (FL)", "p_fl", "t_fl"),
        ("Dianteiro Dir (FR)", "p_fr", "t_fr"),
        ("Traseiro  Esq (RL)", "p_rl", "t_rl"),
        ("Traseiro  Dir (RR)", "p_rr", "t_rr"),
    ]

    acoes_box = []
    status_temps = {}

    print("\n" + "-" * 64)
    print("1. AJUSTE DE PRESSAO DOS PNEUS (Alvo quente: 26.5 psi)")
    print("-" * 64)
    for nome, chave_p, _ in rodas:
        media_p = sum(d[chave_p] for d in dados_quentes) / n
        texto, acao = diagnostico_pressao(media_p)
        print(f"{nome}: {media_p:5.2f} psi | {texto}")
        if acao:
            acoes_box.append(f"Pressao {nome}: {acao}")

    print("\n" + "-" * 64)
    print("2. TEMPERATURA INTERNA & DUTOS DE FREIO (Alvo: 75 - 95 C)")
    print("-" * 64)
    for nome, _, chave_t in rodas:
        media_t = sum(d[chave_t] for d in dados_quentes) / n
        texto, estado = diagnostico_temp(media_t)
        print(f"{nome}: {media_t:5.1f} C | {texto}")
        status_temps[nome] = estado

    # Recomendacao de dutos (so recomenda se o par dianteiro/traseiro estiver fora)
    if status_temps["Dianteiro Esq (FL)"] == "quente" or status_temps["Dianteiro Dir (FR)"] == "quente":
        acoes_box.append("Duto dianteiro: ABRIR 1 ponto (pneu dianteiro passou de 95 C)")
    elif status_temps["Dianteiro Esq (FL)"] == "frio" and status_temps["Dianteiro Dir (FR)"] == "frio":
        acoes_box.append("Duto dianteiro: FECHAR 1 ponto (dianteiros abaixo de 75 C)")

    if status_temps["Traseiro  Esq (RL)"] == "quente" or status_temps["Traseiro  Dir (RR)"] == "quente":
        acoes_box.append("Duto traseiro: ABRIR 1 ponto (pneu traseiro passou de 95 C)")
    elif status_temps["Traseiro  Esq (RL)"] == "frio" and status_temps["Traseiro  Dir (RR)"] == "frio":
        acoes_box.append("Duto traseiro: FECHAR 1 ponto (traseiros abaixo de 75 C)")

    print("\n" + "-" * 64)
    print("3. ELETRONICA E VELOCIDADE (TC / ABS)")
    print("-" * 64)
    tc_ativo_pct = (sum(1 for d in dados_quentes if d["tc"] > 0) / n) * 100
    abs_ativo_pct = (sum(1 for d in dados_quentes if d["abs"] > 0) / n) * 100
    vel_max = max(d["vel"] for d in dados_quentes)

    print(f"Velocidade maxima na sessao : {vel_max:.1f} km/h")
    print(f"TC atuando (tempo total)    : {tc_ativo_pct:.1f}%")
    if tc_ativo_pct > 18:
        print("  -> Dica: TC atuando bastante. Se sentir o carro preso nas saidas, baixe 1 ponto no TC1.")
        acoes_box.append("TC1: avaliar baixar 1 ponto (TC atuou demais)")
    elif tc_ativo_pct < 3:
        print("  -> Dica: TC atuando bem pouco. Se estiver escapando de traseira, suba 1 ponto no TC1.")
    else:
        print("  -> Dica: Uso de TC equilibrado.")

    print(f"ABS atuando (tempo total)   : {abs_ativo_pct:.1f}%")
    if abs_ativo_pct > 15:
        print("  -> Dica: ABS atuando muito. Alivie a entrada de freio ou ajuste o balanco de freio.")
        acoes_box.append("Freio: ABS atuando muito (revisar balanco/frenagem)")
    else:
        print("  -> Dica: Uso de ABS normal.")

    print("\n" + "=" * 64)
    print("              RESUMO RAPIDO - O QUE FAZER NO BOX")
    print("=" * 64)
    if not acoes_box:
        print("Tudo dentro da janela ideal! Mantenha o acerto e foque na pista.")
    else:
        for i, item in enumerate(acoes_box, 1):
            print(f" {i}. {item}")
    print("=" * 64)


if __name__ == "__main__":
    main()