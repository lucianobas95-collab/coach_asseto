import ctypes
from ctypes import wintypes
import mmap
import time
import csv
import json
import os
import sys
import glob
import socket
import struct
import subprocess
import threading
import queue
from datetime import datetime
from collections import defaultdict
import tkinter as tk
from tkinter import scrolledtext

FILE_MAP_READ = 0x0004
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.OpenFileMappingW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.OpenFileMappingW.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

# Configuracao da Broadcasting API (UDP) do ACC
UDP_IP = "127.0.0.1"
UDP_PORT = 9000
UDP_SENHA = b"asd"
MSG_REGISTER = 1
MSG_REALTIME_UPDATE = 2
MSG_REALTIME_CAR_UPDATE = 3


def empacotar_string(b):
    return struct.pack("<H", len(b)) + b


def memoria_acc_existe(nome):
    handle = kernel32.OpenFileMappingW(FILE_MAP_READ, False, nome)
    if handle:
        kernel32.CloseHandle(handle)
        return True
    return False


def pasta_base():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def caminho_referencia_pista(pista_nome):
    pasta_ref = os.path.join(pasta_base(), "referencias")
    os.makedirs(pasta_ref, exist_ok=True)
    pista_limpa = "".join(c for c in pista_nome.lower() if c.isalnum() or c == "_") or "pista"
    return os.path.join(pasta_ref, f"{pista_limpa}.json")


def caminho_historico():
    pasta_ref = os.path.join(pasta_base(), "referencias")
    os.makedirs(pasta_ref, exist_ok=True)
    return os.path.join(pasta_ref, "historico.json")


def carregar_historico():
    caminho = caminho_historico()
    if not os.path.exists(caminho):
        return {}
    try:
        with open(caminho, mode="r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def registrar_historico_evolucao(pista_nome, carro_nome, tempo_ms):
    """Salva o melhor tempo do dia/carro para a pista em referencias/historico.json."""
    if not pista_nome or tempo_ms <= 30000:
        return
    chave_pista = "".join(c for c in pista_nome.lower() if c.isalnum() or c == "_") or "pista"
    hoje = datetime.now().strftime("%Y-%m-%d")
    carro_limpo = (carro_nome or "GT3").strip() or "GT3"

    hist = carregar_historico()
    lista = hist.get(chave_pista, [])

    atualizou = False
    for item in lista:
        if item.get("data") == hoje and item.get("carro") == carro_limpo:
            if int(tempo_ms) < int(item.get("melhor_ms", 999999999)):
                item["melhor_ms"] = int(tempo_ms)
                item["melhor_str"] = formatar_tempo(tempo_ms)
                atualizou = True
            else:
                return
            break

    if not atualizou:
        lista.append({
            "data": hoje,
            "carro": carro_limpo,
            "melhor_ms": int(tempo_ms),
            "melhor_str": formatar_tempo(tempo_ms),
        })

    hist[chave_pista] = lista[-30:]
    try:
        with open(caminho_historico(), mode="w", encoding="utf-8") as f:
            json.dump(hist, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def carregar_referencia_pista(pista_nome):
    caminho = caminho_referencia_pista(pista_nome)
    if not os.path.exists(caminho):
        return None
    try:
        with open(caminho, mode="r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def salvar_referencia_pista(pista_nome, melhor_ms, trechos_dict):
    caminho = caminho_referencia_pista(pista_nome)
    dados = {
        "pista": pista_nome,
        "melhor_tempo_ms": int(melhor_ms),
        "melhor_tempo_str": formatar_tempo(melhor_ms),
        "data": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "trechos": {str(k): v for k, v in trechos_dict.items()},
    }
    try:
        with open(caminho, mode="w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def resumir_amostras_trecho(amostras_trecho, tempo_ms):
    if not amostras_trecho:
        return None
    vels = [a["vel"] for a in amostras_trecho]
    gas_vals = [a["gas"] for a in amostras_trecho]
    brake_vals = [a["brake"] for a in amostras_trecho]
    tc_hits = sum(1 for a in amostras_trecho if a["tc"] > 0)
    abs_hits = sum(1 for a in amostras_trecho if a["abs"] > 0)
    freou_em = [a["pos"] for a in amostras_trecho if a["brake"] >= 15.0]
    acel_full_em = [a["pos"] for a in amostras_trecho if a["gas"] >= 80.0]

    n = len(amostras_trecho)
    return {
        "tempo_ms": int(tempo_ms),
        "vel_min": round(min(vels), 1),
        "vel_med": round(sum(vels) / n, 1),
        "gas_med": round(sum(gas_vals) / n, 1),
        "brake_max": round(max(brake_vals), 1),
        "tc_pct": round((tc_hits / n) * 100.0, 1),
        "abs_pct": round((abs_hits / n) * 100.0, 1),
        "ponto_freio": round(freou_em[0], 4) if freou_em else None,
        "ponto_gas": round(acel_full_em[-1], 4) if acel_full_em else None,
    }


def explicar_motivo_trecho(atual, ref, perdeu=True):
    """Compara o trecho atual com a referencia e retorna o motivo mais relevante."""
    if not atual or not ref:
        return ""

    candidatos = []

    dv_min = atual.get("vel_min", 0) - ref.get("vel_min", 0)
    if perdeu and dv_min <= -3.5:
        candidatos.append((abs(dv_min) * 1.3, f"passou {int(round(abs(dv_min)))} quilômetros por hora mais lento"))
    elif not perdeu and dv_min >= 3.5:
        candidatos.append((abs(dv_min) * 1.3, f"carregou {int(round(abs(dv_min)))} quilômetros por hora a mais"))

    dgas = atual.get("gas_med", 0) - ref.get("gas_med", 0)
    if perdeu and dgas <= -6.0:
        candidatos.append((abs(dgas) * 0.9, "acelerou mais tarde na saída"))
    elif not perdeu and dgas >= 6.0:
        candidatos.append((abs(dgas) * 0.9, "acelerou mais cedo na saída"))

    pf_a = atual.get("ponto_freio")
    pf_r = ref.get("ponto_freio")
    if pf_a is not None and pf_r is not None:
        dpf = pf_a - pf_r
        if abs(dpf) < 0.05:
            if perdeu and dpf <= -0.0025:
                candidatos.append((abs(dpf) * 2000, "freou mais cedo"))
            elif not perdeu and dpf >= 0.0025:
                candidatos.append((abs(dpf) * 2000, "freou mais tarde"))

    dtc = atual.get("tc_pct", 0) - ref.get("tc_pct", 0)
    if perdeu and dtc >= 12.0:
        candidatos.append((abs(dtc) * 0.5, "TC segurou mais na saída"))
    elif not perdeu and dtc <= -12.0:
        candidatos.append((abs(dtc) * 0.5, "menos intervenção do TC"))

    dabs = atual.get("abs_pct", 0) - ref.get("abs_pct", 0)
    if perdeu and dabs >= 10.0:
        candidatos.append((abs(dabs) * 0.45, "ABS atuou mais na freada"))
    elif not perdeu and dabs <= -10.0:
        candidatos.append((abs(dabs) * 0.45, "freada mais limpa no ABS"))

    if not candidatos:
        return ""
    candidatos.sort(key=lambda x: x[0], reverse=True)
    return candidatos[0][1]


class SPageFilePhysics(ctypes.Structure):
    _fields_ = [
        ("packetId", ctypes.c_int32),
        ("gas", ctypes.c_float),
        ("brake", ctypes.c_float),
        ("fuel", ctypes.c_float),
        ("gear", ctypes.c_int32),
        ("rpms", ctypes.c_int32),
        ("steerAngle", ctypes.c_float),
        ("speedKmh", ctypes.c_float),
        ("velocity", ctypes.c_float * 3),
        ("accG", ctypes.c_float * 3),
        ("wheelSlip", ctypes.c_float * 4),
        ("wheelLoad", ctypes.c_float * 4),
        ("wheelsPressure", ctypes.c_float * 4),
        ("wheelAngularSpeed", ctypes.c_float * 4),
        ("tyreWear", ctypes.c_float * 4),
        ("tyreDirtyLevel", ctypes.c_float * 4),
        ("tyreCoreTemperature", ctypes.c_float * 4),
        ("camberRAD", ctypes.c_float * 4),
        ("suspensionTravel", ctypes.c_float * 4),
        ("drs", ctypes.c_float),
        ("tc", ctypes.c_float),
        ("heading", ctypes.c_float),
        ("pitch", ctypes.c_float),
        ("roll", ctypes.c_float),
        ("cgHeight", ctypes.c_float),
        ("carDamage", ctypes.c_float * 5),
        ("numberOfTyresOut", ctypes.c_int32),
        ("pitLimiterOn", ctypes.c_int32),
        ("abs", ctypes.c_float),
    ]


class SPageFileGraphic(ctypes.Structure):
    _fields_ = [
        ("packetId", ctypes.c_int32),
        ("status", ctypes.c_int32),
        ("session", ctypes.c_int32),
        ("currentTime", ctypes.c_wchar * 15),
        ("lastTime", ctypes.c_wchar * 15),
        ("bestTime", ctypes.c_wchar * 15),
        ("split", ctypes.c_wchar * 15),
        ("completedLaps", ctypes.c_int32),
        ("position", ctypes.c_int32),
        ("iCurrentTime", ctypes.c_int32),
        ("iLastTime", ctypes.c_int32),
        ("iBestTime", ctypes.c_int32),
        ("sessionTimeLeft", ctypes.c_float),
        ("distanceTraveled", ctypes.c_float),
        ("isInPit", ctypes.c_int32),
        ("currentSectorIndex", ctypes.c_int32),
        ("lastSectorTime", ctypes.c_int32),
        ("numberOfLaps", ctypes.c_int32),
        ("tyreCompound", ctypes.c_wchar * 33),
        ("replayTimeMultiplier", ctypes.c_float),
        ("normalizedCarPosition", ctypes.c_float),
    ]


class SPageFileStatic(ctypes.Structure):
    _fields_ = [
        ("smVersion", ctypes.c_wchar * 15),
        ("acVersion", ctypes.c_wchar * 15),
        ("numberOfSessions", ctypes.c_int32),
        ("numCars", ctypes.c_int32),
        ("carModel", ctypes.c_wchar * 33),
        ("track", ctypes.c_wchar * 33),
    ]


NOMES_GENERICOS = [f"trecho {i}" for i in range(1, 11)]

MAPA_PISTAS = {
    "monza": ["reta principal", "Retifilo", "Curva Grande", "Roggia", "Lesmo 1", "Lesmo 2", "reta Serraglio", "Ascari", "reta oposta", "Parabolica"],
    "spa": ["La Source", "Eau Rouge e Raidillon", "reta Kemmel", "Les Combes", "Bruxelles", "Pouhon", "Campus", "Stavelot", "Blanchimont", "Bus Stop"],
    "brands_hatch": ["Paddock Hill", "Druids", "Graham Hill", "Surtees", "reta Pilgrim", "Hawthorn", "Westfield", "Dingle Dell", "Sheene e Stirlings", "Clark"],
    "silverstone": ["Abbey e Farm", "Village", "The Loop", "reta Wellington", "Brooklands e Luffield", "Copse", "Maggotts e Becketts", "reta Hangar", "Stowe", "Vale e Club"],
    "paul_ricard": ["reta principal", "chicane Verrerie", "Hotel", "reta Mistral", "chicane Mistral", "Signes", "Beausset", "Bendor", "Du Pont", "Virage du Pont"],
    "misano": ["Variante del Parco", "Rio", "Quercia", "Tramonto", "Curvone", "Carro", "Misano 1", "Misano 2", "setor final", "reta dos boxes"],
    "zandvoort": ["Tarzan", "Gerlach e Hugenholtz", "Hunzerug e Rob Slotemaker", "Scheivlak", "Masters", "Renault", "Hans Ernst", "Kumho", "Arie Luyendyk", "reta principal"],
    "hungaroring": ["Curva 1", "Curva 2 e 3", "Curva 4", "Curva 5", "chicane 6 e 7", "Curva 8 e 9", "Curva 11", "Curva 12", "Curva 13", "Curva 14"],
    "nurburgring": ["Mercedes Arena", "Curva 4 e 5", "Ford Kurve", "Dunlop Kehre", "Schumacher S", "Kurzanbindung", "Bit Kurve", "NGK Chicane", "Coca Cola Kurve", "reta principal"],
    "barcelona": ["Elf", "Renault", "Repsol", "Seat", "curva 7 e 8", "Campsa", "reta oposta", "La Caixa", "Banc Sabadell", "setor final"],
}

CABECALHO_CSV = [
    "volta", "posicao_pista_0_1", "tempo_volta_ms",
    "velocidade_kmh", "marcha", "rpm",
    "acelerador", "freio", "volante",
    "tc_ativo", "abs_ativo",
    "pressao_fl", "pressao_fr", "pressao_rl", "pressao_rr",
    "temp_fl", "temp_fr", "temp_rl", "temp_rr",
    "combustivel_l",
    "slip_fl", "slip_fr", "slip_rl", "slip_rr",
]


def obter_nomes_trechos(nome_pista):
    chave = nome_pista.lower().strip()
    for pista, nomes in MAPA_PISTAS.items():
        if pista in chave:
            return nomes
    return NOMES_GENERICOS


def extrair_pista_arquivo(caminho_csv):
    nome = os.path.basename(caminho_csv).lower()
    for prefixo in ("weekend_", "sessao_"):
        if nome.startswith(prefixo):
            resto = nome[len(prefixo):]
            partes = resto.rsplit("_", 2)
            if len(partes) >= 3:
                return partes[0]
            return resto.replace(".csv", "")
    return ""


def fechar_shm(shm):
    if shm is not None:
        try:
            shm.close()
        except Exception:
            pass
    return None


def abrir_novo_csv(pasta_logs, pista_nome):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    pista_limpa = "".join(c for c in pista_nome.lower() if c.isalnum() or c == "_") or "pista"
    caminho = os.path.join(pasta_logs, f"weekend_{pista_limpa}_{timestamp}.csv")
    f = open(caminho, mode="w", newline="", encoding="utf-8")
    writer = csv.writer(f, delimiter=";")
    writer.writerow(CABECALHO_CSV)
    return f, writer, caminho


def fechar_csv(f, caminho, amostras):
    if f is not None:
        try:
            f.flush()
            f.close()
        except Exception:
            pass
        if amostras == 0 and caminho and os.path.exists(caminho):
            try:
                os.remove(caminho)
            except Exception:
                pass
    return None, None, None


def formatar_tempo(ms):
    if ms <= 0:
        return "--:--.---"
    minutos = int(ms // 60000)
    segundos = (ms % 60000) / 1000
    return f"{minutos}:{segundos:06.3f}"


def carregar_dados_csv_mais_recente():
    base = pasta_base()
    pastas = [
        os.path.join(base, "voltas"),
        os.path.join(base, "dist", "voltas"),
        os.path.join(os.path.dirname(base), "voltas"),
    ]
    arquivos = []
    for p in pastas:
        if os.path.isdir(p):
            arquivos.extend(glob.glob(os.path.join(p, "weekend_*.csv")))
            arquivos.extend(glob.glob(os.path.join(p, "sessao_*.csv")))
    if not arquivos:
        return [], None

    arquivos.sort(key=os.path.getmtime, reverse=True)
    for arq in arquivos:
        tmp = []
        try:
            with open(arq, mode="r", encoding="utf-8") as f:
                reader = csv.DictReader(f, delimiter=";")
                for linha in reader:
                    try:
                        vel = float(linha["velocidade_kmh"])
                        p_fl = float(linha["pressao_fl"])
                        p_fr = float(linha["pressao_fr"])
                        p_rl = float(linha["pressao_rl"])
                        p_rr = float(linha["pressao_rr"])
                        if vel < 80.0:
                            continue
                        if not all(20.0 <= p <= 32.0 for p in (p_fl, p_fr, p_rl, p_rr)):
                            continue

                        def ler_float_opc(chave):
                            val = linha.get(chave, "")
                            if val == "" or val is None:
                                return None
                            try:
                                return float(val)
                            except ValueError:
                                return None

                        tmp.append({
                            "volta": int(linha["volta"]),
                            "pos": ler_float_opc("posicao_pista_0_1") or 0.0,
                            "tempo_ms": int(float(linha.get("tempo_volta_ms", 0))),
                            "vel": vel,
                            "gas": ler_float_opc("acelerador") or 0.0,
                            "brake": ler_float_opc("freio") or 0.0,
                            "steer": ler_float_opc("volante") or 0.0,
                            "tc": float(linha["tc_ativo"]),
                            "abs": float(linha["abs_ativo"]),
                            "p_fl": p_fl,
                            "p_fr": p_fr,
                            "p_rl": p_rl,
                            "p_rr": p_rr,
                            "t_fl": float(linha["temp_fl"]),
                            "t_fr": float(linha["temp_fr"]),
                            "t_rl": float(linha["temp_rl"]),
                            "t_rr": float(linha["temp_rr"]),
                            "fuel": ler_float_opc("combustivel_l"),
                            "s_fl": ler_float_opc("slip_fl"),
                            "s_fr": ler_float_opc("slip_fr"),
                            "s_rl": ler_float_opc("slip_rl"),
                            "s_rr": ler_float_opc("slip_rr"),
                        })
                    except (ValueError, KeyError):
                        continue
        except Exception:
            continue
        if tmp:
            return tmp, arq
    return [], None


def gerar_texto_engenheiro():
    dados, caminho_usado = carregar_dados_csv_mais_recente()
    if not caminho_usado:
        return "Nenhum arquivo CSV encontrado.\nCorra pelo menos 2 voltas primeiro!"
    if not dados:
        return "Nenhum CSV com voltas em ritmo de corrida foi encontrado."

    voltas_unicas = sorted(set(d["volta"] for d in dados))
    if len(voltas_unicas) >= 3:
        dados_quentes = [d for d in dados if d["volta"] >= voltas_unicas[2]]
    elif len(voltas_unicas) == 2:
        dados_quentes = [d for d in dados if d["volta"] > voltas_unicas[0]]
    else:
        dados_quentes = dados

    if not dados_quentes:
        dados_quentes = dados

    n = len(dados_quentes)
    voltas_analisadas = sorted(set(d["volta"] for d in dados_quentes))

    def mediana(valores):
        ord_v = sorted(valores)
        m = len(ord_v)
        if m == 0:
            return 0.0
        meio = m // 2
        if m % 2 == 0:
            return (ord_v[meio - 1] + ord_v[meio]) / 2.0
        return ord_v[meio]

    tempos_por_volta = defaultdict(int)
    for d in dados:
        if d["tempo_ms"] > tempos_por_volta[d["volta"]]:
            tempos_por_volta[d["volta"]] = d["tempo_ms"]
    voltas_validas_tempo = [(v, t) for v, t in sorted(tempos_por_volta.items()) if t > 30000]
    tempos_validos = [t for _, t in voltas_validas_tempo]
    melhor_ms = min(tempos_validos) if tempos_validos else 0
    melhor_str = formatar_tempo(melhor_ms) if melhor_ms > 0 else "--:--.---"

    linhas = [
        "=" * 62,
        "   ENGENHEIRO DE PISTA ACC v1.1 - RELATORIO DE BOX",
        "=" * 62,
        f"Arquivo   : {os.path.basename(caminho_usado)}",
        f"Voltas    : {len(voltas_unicas)} total | Analisadas (quentes): {voltas_analisadas[0]}-{voltas_analisadas[-1]}",
        f"Melhor    : {melhor_str}  ({n} amostras >= 80 km/h)",
        "",
        "1. PRESSAO DOS PNEUS (Mediana quente | Alvo: 26.5 psi)",
        "-" * 62,
    ]

    rodas = [
        ("Dianteiro Esq (FL)", "p_fl", "t_fl"),
        ("Dianteiro Dir (FR)", "p_fr", "t_fr"),
        ("Traseiro  Esq (RL)", "p_rl", "t_rl"),
        ("Traseiro  Dir (RR)", "p_rr", "t_rr"),
    ]
    acoes = []
    temps = {}

    for nome, kp, _ in rodas:
        vals_p = [d[kp] for d in dados_quentes]
        mp = mediana(vals_p)
        p_min, p_max = min(vals_p), max(vals_p)
        diff = 26.5 - mp
        cliques = round(diff * 10)
        if mp < 26.0:
            st = f"BAIXA -> SUBIR {abs(cliques)} clq (+{abs(diff):.2f} psi)"
            acoes.append(f"Pressao {nome}: SUBIR {abs(cliques)} cliques")
        elif mp > 27.0:
            st = f"ALTA  -> BAIXAR {abs(cliques)} clq ({diff:.2f} psi)"
            acoes.append(f"Pressao {nome}: BAIXAR {abs(cliques)} cliques")
        else:
            st = "IDEAL (26.0 - 27.0 psi)"
        linhas.append(f"{nome}: {mp:5.2f} psi [{p_min:.1f}-{p_max:.1f}] | {st}")

    linhas += ["", "2. TEMPERATURA INTERNA (Mediana | Alvo: 75 - 95 C)", "-" * 62]
    for nome, _, kt in rodas:
        mt = mediana([d[kt] for d in dados_quentes])
        if mt < 75.0:
            st, est = "FRIO", "frio"
        elif mt > 95.0:
            st, est = "QUENTE", "quente"
        else:
            st, est = "IDEAL", "ideal"
        temps[nome] = est
        linhas.append(f"{nome}: {mt:5.1f} C | {st}")

    if temps["Dianteiro Esq (FL)"] == "quente" or temps["Dianteiro Dir (FR)"] == "quente":
        acoes.append("Duto dianteiro: ABRIR 1 ponto")
    elif temps["Dianteiro Esq (FL)"] == "frio" and temps["Dianteiro Dir (FR)"] == "frio":
        acoes.append("Duto dianteiro: FECHAR 1 ponto")

    if temps["Traseiro  Esq (RL)"] == "quente" or temps["Traseiro  Dir (RR)"] == "quente":
        acoes.append("Duto traseiro: ABRIR 1 ponto")
    elif temps["Traseiro  Esq (RL)"] == "frio" and temps["Traseiro  Dir (RR)"] == "frio":
        acoes.append("Duto traseiro: FECHAR 1 ponto")

    tc_pct = (sum(1 for d in dados_quentes if d["tc"] > 0) / n) * 100
    abs_pct = (sum(1 for d in dados_quentes if d["abs"] > 0) / n) * 100
    vel_max = max(d["vel"] for d in dados_quentes)

    linhas += [
        "",
        "3. ELETRONICA E VELOCIDADE",
        "-" * 62,
        f"Velocidade maxima : {vel_max:.1f} km/h",
        f"TC atuando        : {tc_pct:.1f}%",
        f"ABS atuando       : {abs_pct:.1f}%",
    ]

    # 4. Combustivel e estrategia (v1.1 Passo 1)
    linhas += ["", "4. COMBUSTIVEL E ESTRATEGIA", "-" * 62]
    fuel_por_volta = defaultdict(list)
    for d in dados:
        if d["fuel"] is not None and d["fuel"] > 0:
            fuel_por_volta[d["volta"]].append(d["fuel"])

    consumos_volta = []
    for v in sorted(fuel_por_volta.keys()):
        vals_f = fuel_por_volta[v]
        if len(vals_f) >= 10:
            gasto = vals_f[0] - vals_f[-1]
            if 0.8 <= gasto <= 8.0:
                consumos_volta.append(gasto)

    if consumos_volta and melhor_ms > 30000:
        l_por_volta = mediana(consumos_volta)
        seg_volta = melhor_ms / 1000.0
        linhas.append(f"Consumo real medio : {l_por_volta:.2f} L/volta ({len(consumos_volta)} voltas)")
        for dur_min in (15, 20, 30):
            qtd_voltas = int((dur_min * 60) // seg_volta) + 1
            litros_ideal = round(qtd_voltas * l_por_volta)
            litros_seg = round((qtd_voltas + 1) * l_por_volta)
            linhas.append(f"Corrida {dur_min:2d} min     : ~{qtd_voltas:2d} voltas -> {litros_ideal:2d} L (seguro: {litros_seg:2d} L)")
    elif consumos_volta:
        l_por_volta = mediana(consumos_volta)
        linhas.append(f"Consumo real medio : {l_por_volta:.2f} L/volta")
        linhas.append("Complete uma volta valida para calcular por tempo.")
    else:
        linhas.append("Sem dados de combustivel neste CSV ainda.")
        linhas.append("Corra a partir da v1.1 para medir L/volta real.")

    # 5. Consistencia e queda de ritmo (v1.1 Passo 2)
    linhas += ["", "5. CONSISTENCIA E QUEDA DE RITMO", "-" * 62]
    if len(tempos_validos) >= 2:
        media_ms = sum(tempos_validos) / len(tempos_validos)
        pior_ms = max(tempos_validos)
        spread_s = (pior_ms - melhor_ms) / 1000.0
        desvio_s = (sum(t - melhor_ms for t in tempos_validos) / len(tempos_validos)) / 1000.0
        linhas.append(f"Media das voltas   : {formatar_tempo(media_ms)} ({len(tempos_validos)} voltas)")
        linhas.append(f"Desvio da melhor   : +{desvio_s:.2f}s | Oscilacao (max-min): {spread_s:.2f}s")

        if len(tempos_validos) >= 4:
            meio = len(tempos_validos) // 2
            m_ini = sum(tempos_validos[:meio]) / meio
            m_fim = sum(tempos_validos[meio:]) / (len(tempos_validos) - meio)
            queda_s = (m_fim - m_ini) / 1000.0
            if queda_s >= 0.35:
                linhas.append(f"Ritmo (1a vs 2a)   : QUEDA de +{queda_s:.2f}s na parte final")
            elif queda_s <= -0.35:
                linhas.append(f"Ritmo (1a vs 2a)   : MELHORA de {queda_s:.2f}s na parte final")
            else:
                linhas.append(f"Ritmo (1a vs 2a)   : ESTAVEL ({queda_s:+.2f}s)")
    else:
        linhas.append("Complete pelo menos 2 voltas validas para medir ritmo.")

    pista_csv = extrair_pista_arquivo(caminho_usado)
    nomes_t = obter_nomes_trechos(pista_csv)
    tempos_trecho_por_volta = defaultdict(list)
    amostras_VT = defaultdict(list)
    for d in dados:
        idx_t = min(int(max(0.0, d["pos"]) * 10), 9)
        amostras_VT[(d["volta"], idx_t)].append(d["tempo_ms"])

    for (v, idx_t), ts in amostras_VT.items():
        if len(ts) >= 2:
            dt = max(ts) - min(ts)
            if 1000 < dt < 30000:
                tempos_trecho_por_volta[idx_t].append(dt)

    variacao_trechos = []
    for idx_t, dts in tempos_trecho_por_volta.items():
        if len(dts) >= 2:
            osc_s = (max(dts) - min(dts)) / 1000.0
            variacao_trechos.append((osc_s, nomes_t[idx_t], len(dts)))

    if variacao_trechos:
        variacao_trechos.sort(key=lambda x: x[0], reverse=True)
        linhas.append("Trechos mais inconstantes:")
        for osc_s, nome_t, qtd_v in variacao_trechos[:3]:
            linhas.append(f"  - {nome_t:<22}: variou {osc_s:.2f}s ({qtd_v} voltas)")

    # 6. Historico de evolucao por pista (v1.1 Passo 3)
    linhas += ["", f"6. HISTORICO DE EVOLUCAO ({(pista_csv or 'pista').upper()})", "-" * 62]
    hist = carregar_historico()
    chave_p = "".join(c for c in pista_csv.lower() if c.isalnum() or c == "_")
    lista_hist = hist.get(chave_p, [])
    if lista_hist:
        recorde_ms = min(int(x.get("melhor_ms", 999999999)) for x in lista_hist)
        for item in lista_hist[-8:]:
            t_ms = int(item.get("melhor_ms", 0))
            diff_s = (t_ms - recorde_ms) / 1000.0
            tag = "RECORDE" if t_ms == recorde_ms else f"+{diff_s:.3f}s"
            carro_curto = str(item.get("carro", "GT3"))[:18]
            linhas.append(f"  {item.get('data', '--')} | {carro_curto:<18} | {item.get('melhor_str', '--')} ({tag})")
    else:
        linhas.append("Sem historico salvo para esta pista ainda.")
        linhas.append("Complete uma volta valida na v1.1 para iniciar.")

    # 7. Equilibrio do carro: subesterco / sobresterco (v1.1 Passo 4)
    linhas += ["", "7. EQUILIBRIO DO CARRO (SUBESTERCO / SOBRESTERCO)", "-" * 62]
    amostras_slip = [
        d for d in dados_quentes
        if d["s_fl"] is not None and d["s_fr"] is not None
        and d["s_rl"] is not None and d["s_rr"] is not None
        and abs(d["steer"]) >= 0.08
    ]
    if len(amostras_slip) >= 15:
        entrada = [d for d in amostras_slip if d["brake"] >= 10.0]
        saida = [d for d in amostras_slip if d["gas"] >= 25.0 and d["brake"] < 5.0]

        def diagnosticar_fase(lista_f):
            if len(lista_f) < 5:
                return None, 0.0, 0.0
            f_med = sum((abs(x["s_fl"]) + abs(x["s_fr"])) / 2.0 for x in lista_f) / len(lista_f)
            r_med = sum((abs(x["s_rl"]) + abs(x["s_rr"])) / 2.0 for x in lista_f) / len(lista_f)
            diff = f_med - r_med
            if diff >= 0.15:
                return "SUB", f_med, r_med
            if diff <= -0.15:
                return "SOBRE", f_med, r_med
            return "EQ", f_med, r_med

        est_ent, f_ent, r_ent = diagnosticar_fase(entrada)
        if est_ent == "SUB":
            linhas.append(f"Entrada/Frenagem : SUBESTERCO (frente {f_ent:.2f} vs tras {r_ent:.2f})")
            acoes.append("Entrada: baixar balanco de freio (-0.5%) ou amolecer barra diant.")
        elif est_ent == "SOBRE":
            linhas.append(f"Entrada/Frenagem : SOBRESTERCO (frente {f_ent:.2f} vs tras {r_ent:.2f})")
            acoes.append("Entrada: subir balanco de freio (+0.5%) para estabilizar traseira")
        elif est_ent == "EQ":
            linhas.append(f"Entrada/Frenagem : EQUILIBRADO (frente {f_ent:.2f} vs tras {r_ent:.2f})")
        else:
            linhas.append("Entrada/Frenagem : poucas amostras de curva freada")

        est_sai, f_sai, r_sai = diagnosticar_fase(saida)
        if est_sai == "SUB":
            linhas.append(f"Saida/Tracao     : SUBESTERCO (frente {f_sai:.2f} vs tras {r_sai:.2f})")
            acoes.append("Saida: diminuir asa traseira (-1) ou amolecer barra diant.")
        elif est_sai == "SOBRE":
            linhas.append(f"Saida/Tracao     : SOBRESTERCO (frente {f_sai:.2f} vs tras {r_sai:.2f})")
            acoes.append("Saida: subir TC1 (+1) ou amolecer barra traseira")
        elif est_sai == "EQ":
            linhas.append(f"Saida/Tracao     : EQUILIBRADO (frente {f_sai:.2f} vs tras {r_sai:.2f})")
        else:
            linhas.append("Saida/Tracao     : poucas amostras de tracao em curva")
    else:
        linhas.append("Sem dados de wheelSlip neste CSV ainda.")
        linhas.append("Corra a partir da v1.1 Passo 4 para diagnosticar.")

    linhas += [
        "",
        "=" * 62,
        "              RESUMO - O QUE FAZER NO BOX",
        "=" * 62,
    ]
    if not acoes:
        linhas.append("Tudo dentro da janela ideal!")
    else:
        for i, a in enumerate(acoes, 1):
            linhas.append(f" {i}. {a}")
    return "\n".join(linhas)


class ACCCoachGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("ACC Coach & Engenheiro v1.1")
        self.root.geometry("560x625")
        self.root.configure(bg="#121212")
        self.root.resizable(False, False)

        self.rodando = False
        self.voz_ativa = tk.BooleanVar(value=True)
        self.fila_voz = queue.Queue()
        self.thread_telemetria = None
        self.thread_udp = None

        self.carros_udp = {}
        self.lock_udp = threading.Lock()

        self._montar_interface()
        threading.Thread(target=self._worker_voz, daemon=True).start()
        self.root.protocol("WM_DELETE_WINDOW", self._ao_fechar)

    def _montar_interface(self):
        topo = tk.Frame(self.root, bg="#1E1E1E", padx=15, pady=12)
        topo.pack(fill="x", padx=12, pady=(12, 8))

        tk.Label(topo, text="ACC COACH v1.1", font=("Segoe UI", 16, "bold"), fg="#FFFFFF", bg="#1E1E1E").pack(anchor="w")
        self.lbl_status = tk.Label(topo, text="Parado • Clique em Iniciar", font=("Segoe UI", 10), fg="#AAAAAA", bg="#1E1E1E")
        self.lbl_status.pack(anchor="w", pady=(2, 0))
        self.lbl_info = tk.Label(topo, text="Pista: --   |   Pos: --   |   Volta: --   |   Tempo: --:--.---", font=("Consolas", 10), fg="#00E5FF", bg="#1E1E1E")
        self.lbl_info.pack(anchor="w", pady=(6, 0))
        self.lbl_gap = tk.Label(topo, text="Gap Frente: --   |   Gap Atras: --   |   Ref: --:--.---", font=("Consolas", 10), fg="#FFD600", bg="#1E1E1E")
        self.lbl_gap.pack(anchor="w", pady=(2, 0))

        botoes = tk.Frame(self.root, bg="#121212")
        botoes.pack(fill="x", padx=12, pady=6)

        self.btn_iniciar = tk.Button(
            botoes, text="INICIAR COACH", font=("Segoe UI", 10, "bold"),
            bg="#00C853", fg="#121212", activebackground="#00E676",
            relief="flat", padx=14, pady=8, command=self.alternar_coach, cursor="hand2"
        )
        self.btn_iniciar.pack(side="left", expand=True, fill="x", padx=(0, 6))

        btn_eng = tk.Button(
            botoes, text="ABRIR ENGENHEIRO (BOX)", font=("Segoe UI", 10, "bold"),
            bg="#2979FF", fg="#FFFFFF", activebackground="#448AFF",
            relief="flat", padx=14, pady=8, command=self.abrir_engenheiro, cursor="hand2"
        )
        btn_eng.pack(side="left", expand=True, fill="x", padx=(6, 0))

        chk = tk.Checkbutton(
            self.root, text="Voz do Coach ativada", variable=self.voz_ativa,
            font=("Segoe UI", 9), fg="#DDDDDD", bg="#121212",
            selectcolor="#1E1E1E", activebackground="#121212", activeforeground="#FFFFFF"
        )
        chk.pack(anchor="w", padx=14, pady=(2, 6))

        frame_pneus = tk.Frame(self.root, bg="#121212")
        frame_pneus.pack(fill="x", padx=12, pady=4)

        self.cards_pneus = []
        nomes_pneus = [("FL • Diant. Esq", 0, 0), ("FR • Diant. Dir", 0, 1), ("RL • Tras. Esq", 1, 0), ("RR • Tras. Dir", 1, 1)]
        for titulo, r, c in nomes_pneus:
            card = tk.Frame(frame_pneus, bg="#1E1E1E", padx=12, pady=10, highlightbackground="#333333", highlightthickness=1)
            card.grid(row=r, column=c, sticky="nsew", padx=4, pady=4)
            frame_pneus.columnconfigure(c, weight=1)
            tk.Label(card, text=titulo, font=("Segoe UI", 9, "bold"), fg="#BBBBBB", bg="#1E1E1E").pack(anchor="w")
            lbl_psi = tk.Label(card, text="--.-- psi", font=("Consolas", 15, "bold"), fg="#FFFFFF", bg="#1E1E1E")
            lbl_psi.pack(anchor="w", pady=(2, 0))
            lbl_tmp = tk.Label(card, text="--.- °C", font=("Consolas", 10), fg="#AAAAAA", bg="#1E1E1E")
            lbl_tmp.pack(anchor="w")
            self.cards_pneus.append((lbl_psi, lbl_tmp))

        tk.Label(self.root, text="Mensagens do Coach", font=("Segoe UI", 9, "bold"), fg="#AAAAAA", bg="#121212").pack(anchor="w", padx=14, pady=(8, 2))
        self.txt_log = scrolledtext.ScrolledText(
            self.root, height=9, bg="#1A1A1A", fg="#E0E0E0",
            font=("Consolas", 9), relief="flat", state="disabled"
        )
        self.txt_log.pack(fill="both", expand=True, padx=12, pady=(0, 12))

    def log(self, msg):
        hora = datetime.now().strftime("%H:%M:%S")
        def _ins():
            self.txt_log.configure(state="normal")
            self.txt_log.insert("end", f"[{hora}] {msg}\n")
            self.txt_log.see("end")
            self.txt_log.configure(state="disabled")
        self.root.after(0, _ins)

    def falar(self, texto):
        self.log(f"COACH: {texto}")
        if self.voz_ativa.get() and self.fila_voz.qsize() < 3:
            self.fila_voz.put(texto)

    def _worker_voz(self):
        while True:
            texto = self.fila_voz.get()
            if texto is None:
                break
            cmd = (
                'Add-Type -AssemblyName System.Speech; '
                '$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; '
                f'$s.Rate = 1; $s.Speak("{texto}")'
            )
            subprocess.run(["powershell", "-NoProfile", "-Command", cmd], creationflags=0x08000000)
            self.fila_voz.task_done()

    def _cor_pressao(self, psi):
        if psi < 26.0:
            return "#448AFF"
        if psi > 27.0:
            return "#FF5252"
        return "#00E676"

    def _cor_temp(self, temp):
        if temp < 75.0:
            return "#448AFF"
        if temp > 95.0:
            return "#FF5252"
        return "#00E676"

    def _calcular_gaps(self, minha_pos, tempo_volta_ms):
        if minha_pos <= 0:
            return None, None
        ref_seg = (tempo_volta_ms / 1000.0) if tempo_volta_ms > 30000 else 110.0

        with self.lock_udp:
            eu = self.carros_udp.get(minha_pos)
            frente = self.carros_udp.get(minha_pos - 1) if minha_pos > 1 else None
            atras = self.carros_udp.get(minha_pos + 1)

        if not eu:
            return None, None

        eu_prog = eu["laps"] + eu["spline"]
        gap_f = None
        gap_a = None

        if frente:
            diff_f = (frente["laps"] + frente["spline"]) - eu_prog
            if diff_f > 0:
                gap_f = diff_f * ref_seg
        if atras:
            diff_a = eu_prog - (atras["laps"] + atras["spline"])
            if diff_a > 0:
                gap_a = diff_a * ref_seg

        return gap_f, gap_a

    def _loop_udp(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(2.0)
        pacote_reg = (
            struct.pack("<BB", MSG_REGISTER, 4) +
            empacotar_string(b"ACC_Coach") +
            empacotar_string(UDP_SENHA) +
            struct.pack("<i", 250) +
            empacotar_string(b"")
        )
        try:
            sock.sendto(pacote_reg, (UDP_IP, UDP_PORT))
        except OSError:
            pass

        while self.rodando:
            try:
                data, _ = sock.recvfrom(4096)
            except socket.timeout:
                try:
                    sock.sendto(pacote_reg, (UDP_IP, UDP_PORT))
                except OSError:
                    pass
                continue
            except OSError:
                time.sleep(1.0)
                continue

            if len(data) >= 34 and data[0] == MSG_REALTIME_CAR_UPDATE:
                posicao = struct.unpack_from("<H", data, 22)[0]
                spline_pos = struct.unpack_from("<f", data, 28)[0]
                laps = struct.unpack_from("<H", data, 32)[0]
                if posicao > 0:
                    with self.lock_udp:
                        self.carros_udp[posicao] = {"laps": laps, "spline": spline_pos}

        sock.close()

    def alternar_coach(self):
        if not self.rodando:
            self.rodando = True
            self.btn_iniciar.configure(text="PARAR COACH", bg="#D50000", fg="#FFFFFF", activebackground="#FF1744")
            self.lbl_status.configure(text="Aguardando o ACC abrir...", fg="#FFD600")
            self.thread_telemetria = threading.Thread(target=self._loop_telemetria, daemon=True)
            self.thread_udp = threading.Thread(target=self._loop_udp, daemon=True)
            self.thread_telemetria.start()
            self.thread_udp.start()
        else:
            self.rodando = False
            self.btn_iniciar.configure(text="INICIAR COACH", bg="#00C853", fg="#121212", activebackground="#00E676")
            self.lbl_status.configure(text="Parado • Clique em Iniciar", fg="#AAAAAA")

    def _loop_telemetria(self):
        pasta_logs = os.path.join(pasta_base(), "voltas")
        os.makedirs(pasta_logs, exist_ok=True)
        os.makedirs(os.path.join(pasta_base(), "referencias"), exist_ok=True)
        self.falar("Coach de pista iniciado. Aguardando o jogo.")

        physics_shm = graphics_shm = static_shm = None
        arquivo_f = writer = caminho_csv = None
        amostras = 0
        pista_atual = ""
        carro_atual = ""
        sessao_atual = -1
        nomes_trechos = NOMES_GENERICOS
        ultima_volta = ultimo_trecho = ultimo_packet = -1
        volta_offset_weekend = 0
        inicio_trecho_ms = ultimo_aviso_pneu = 0

        melhor_ref_ms = 0
        dados_ref_trecho = {}
        amostras_trecho_atual = []
        trechos_volta_atual = {}

        ultimo_update_ui = 0

        while self.rodando:
            try:
                if physics_shm is None:
                    if not (
                        memoria_acc_existe("Local\\acpmf_physics")
                        and memoria_acc_existe("Local\\acpmf_graphics")
                        and memoria_acc_existe("Local\\acpmf_static")
                    ):
                        time.sleep(1.0)
                        continue
                    physics_shm = mmap.mmap(0, ctypes.sizeof(SPageFilePhysics), "Local\\acpmf_physics", access=mmap.ACCESS_READ)
                    graphics_shm = mmap.mmap(0, ctypes.sizeof(SPageFileGraphic), "Local\\acpmf_graphics", access=mmap.ACCESS_READ)
                    static_shm = mmap.mmap(0, ctypes.sizeof(SPageFileStatic), "Local\\acpmf_static", access=mmap.ACCESS_READ)
                    self.root.after(0, lambda: self.lbl_status.configure(text="Conectado ao ACC", fg="#00E676"))
                    self.falar("Conectado. Boa sessão.")

                phys = SPageFilePhysics.from_buffer_copy(physics_shm)
                graf = SPageFileGraphic.from_buffer_copy(graphics_shm)
                stat = SPageFileStatic.from_buffer_copy(static_shm)

                pista_lida = stat.track.strip()
                carro_lido = stat.carModel.strip()
                if carro_lido:
                    carro_atual = carro_lido

                mudou_pista = bool(pista_lida and pista_lida != pista_atual)
                voltou_sessao = (
                    pista_atual != ""
                    and sessao_atual != -1
                    and graf.session in (0, 1, 2)
                    and sessao_atual in (0, 1, 2)
                    and graf.session < sessao_atual
                )
                reiniciou_corrida = (
                    pista_atual != ""
                    and sessao_atual == 2
                    and graf.session == 2
                    and ultima_volta > 0
                    and graf.completedLaps == 0
                )

                if mudou_pista or voltou_sessao or reiniciou_corrida:
                    arquivo_f, writer, caminho_csv = fechar_csv(arquivo_f, caminho_csv, amostras)
                    with self.lock_udp:
                        self.carros_udp.clear()
                    pista_atual = pista_lida
                    sessao_atual = graf.session
                    nomes_trechos = obter_nomes_trechos(pista_atual)
                    ultimo_trecho = ultima_volta = ultimo_packet = -1
                    volta_offset_weekend = 0
                    amostras = 0
                    amostras_trecho_atual = []
                    trechos_volta_atual = {}

                    ref_salva = carregar_referencia_pista(pista_atual)
                    if ref_salva and ref_salva.get("melhor_tempo_ms", 0) > 30000:
                        melhor_ref_ms = int(ref_salva["melhor_tempo_ms"])
                        dados_ref_trecho = {
                            int(k): v
                            for k, v in ref_salva.get("trechos", {}).items()
                            if isinstance(v, dict) and v.get("tempo_ms", 0) > 0
                        }
                        self.log(f"Referencia carregada ({pista_atual}): {formatar_tempo(melhor_ref_ms)}")
                    else:
                        melhor_ref_ms = 0
                        dados_ref_trecho = {}
                        self.log(f"Sem referencia salva para {pista_atual} ainda.")

                    arquivo_f, writer, caminho_csv = abrir_novo_csv(pasta_logs, pista_atual)
                    self.falar(f"Novo fim de semana em {pista_atual.replace('_', ' ')}.")

                elif pista_atual and sessao_atual != -1 and graf.session != sessao_atual:
                    if ultima_volta >= 0:
                        volta_offset_weekend += ultima_volta + 1
                    with self.lock_udp:
                        self.carros_udp.clear()
                    sessao_atual = graf.session
                    ultimo_trecho = -1
                    ultima_volta = graf.completedLaps
                    ultimo_packet = -1
                    amostras_trecho_atual = []
                    trechos_volta_atual = {}
                    self.log("Nova sessao no mesmo fim de semana (dados acumulados).")

                agora = time.time()
                if agora - ultimo_update_ui > 0.25:
                    ultimo_update_ui = agora
                    p_vals = list(phys.wheelsPressure)
                    t_vals = list(phys.tyreCoreTemperature)
                    ref_ms = graf.iLastTime if graf.iLastTime > 30000 else graf.iBestTime
                    gap_f, gap_a = self._calcular_gaps(graf.position, ref_ms)
                    gf_txt = f"{gap_f:.1f}s" if gap_f is not None else "--"
                    ga_txt = f"{gap_a:.1f}s" if gap_a is not None else "--"
                    ref_txt = formatar_tempo(melhor_ref_ms)
                    info_txt = f"Pista: {pista_atual or '--'}   |   Pos: {graf.position or '--'}   |   Volta: {graf.completedLaps + 1}   |   {graf.currentTime}"
                    gap_txt = f"Gap Frente: {gf_txt}   |   Gap Atras: {ga_txt}   |   Ref: {ref_txt}"

                    def _atualizar_ui(pv=p_vals, tv=t_vals, it=info_txt, gt=gap_txt):
                        self.lbl_info.configure(text=it)
                        self.lbl_gap.configure(text=gt)
                        for i in range(4):
                            lpsi, ltmp = self.cards_pneus[i]
                            lpsi.configure(text=f"{pv[i]:.2f} psi", fg=self._cor_pressao(pv[i]))
                            ltmp.configure(text=f"{tv[i]:.1f} °C", fg=self._cor_temp(tv[i]))
                    self.root.after(0, _atualizar_ui)

                if graf.status == 2 and graf.isInPit == 0 and writer is not None:
                    if phys.packetId != ultimo_packet:
                        ultimo_packet = phys.packetId
                        volta_weekend = volta_offset_weekend + graf.completedLaps + 1
                        writer.writerow([
                            volta_weekend,
                            round(graf.normalizedCarPosition, 4),
                            graf.iCurrentTime,
                            round(phys.speedKmh, 1),
                            phys.gear - 1,
                            phys.rpms,
                            round(phys.gas * 100, 1),
                            round(phys.brake * 100, 1),
                            round(phys.steerAngle, 3),
                            round(phys.tc, 2),
                            round(phys.abs, 2),
                            round(phys.wheelsPressure[0], 2),
                            round(phys.wheelsPressure[1], 2),
                            round(phys.wheelsPressure[2], 2),
                            round(phys.wheelsPressure[3], 2),
                            round(phys.tyreCoreTemperature[0], 1),
                            round(phys.tyreCoreTemperature[1], 1),
                            round(phys.tyreCoreTemperature[2], 1),
                            round(phys.tyreCoreTemperature[3], 1),
                            round(phys.fuel, 2),
                            round(phys.wheelSlip[0], 3),
                            round(phys.wheelSlip[1], 3),
                            round(phys.wheelSlip[2], 3),
                            round(phys.wheelSlip[3], 3),
                        ])
                        amostras += 1
                        if amostras % 20 == 0:
                            arquivo_f.flush()

                        amostras_trecho_atual.append({
                            "pos": graf.normalizedCarPosition,
                            "vel": phys.speedKmh,
                            "gas": phys.gas * 100.0,
                            "brake": phys.brake * 100.0,
                            "tc": phys.tc,
                            "abs": phys.abs,
                        })

                    trecho_atual = min(int(graf.normalizedCarPosition * 10), 9)
                    if ultimo_trecho != -1 and trecho_atual != ultimo_trecho:
                        t_ms = graf.iCurrentTime - inicio_trecho_ms
                        if 1000 < t_ms < 30000:
                            resumo = resumir_amostras_trecho(amostras_trecho_atual, t_ms)
                            if resumo is not None:
                                trechos_volta_atual[ultimo_trecho] = resumo

                            if ultimo_trecho not in dados_ref_trecho:
                                if resumo is not None:
                                    dados_ref_trecho[ultimo_trecho] = resumo
                            else:
                                ref_trecho = dados_ref_trecho[ultimo_trecho]
                                diff_s = (t_ms - ref_trecho["tempo_ms"]) / 1000.0
                                if diff_s >= 0.25:
                                    motivo = explicar_motivo_trecho(resumo, ref_trecho, perdeu=True)
                                    if motivo:
                                        self.falar(f"Perdeu {diff_s:.1f} em {nomes_trechos[ultimo_trecho]}, {motivo}.")
                                    else:
                                        self.falar(f"Perdeu {diff_s:.1f} segundos em {nomes_trechos[ultimo_trecho]}.")
                                elif diff_s <= -0.25:
                                    motivo = explicar_motivo_trecho(resumo, ref_trecho, perdeu=False)
                                    if motivo:
                                        self.falar(f"Ganhou {abs(diff_s):.1f} em {nomes_trechos[ultimo_trecho]}, {motivo}.")
                                    else:
                                        self.falar(f"Ganhou {abs(diff_s):.1f} segundos em {nomes_trechos[ultimo_trecho]}.")
                                    if resumo is not None:
                                        dados_ref_trecho[ultimo_trecho] = resumo
                        amostras_trecho_atual = []
                        inicio_trecho_ms = graf.iCurrentTime
                    if ultimo_trecho == -1:
                        inicio_trecho_ms = graf.iCurrentTime
                    ultimo_trecho = trecho_atual

                    if ultima_volta != -1 and graf.completedLaps > ultima_volta and graf.iLastTime > 30000:
                        seg = graf.iLastTime / 1000
                        self.falar(f"Volta {graf.completedLaps}. {int(seg // 60)} e {seg % 60:.1f}.")

                        registrar_historico_evolucao(pista_atual, carro_atual, graf.iLastTime)

                        if (melhor_ref_ms == 0 or graf.iLastTime < melhor_ref_ms) and len(trechos_volta_atual) >= 8:
                            melhor_ref_ms = graf.iLastTime
                            if salvar_referencia_pista(pista_atual, melhor_ref_ms, trechos_volta_atual):
                                self.falar(f"Nova referência salva! {formatar_tempo(melhor_ref_ms)}.")
                            dados_ref_trecho = dict(trechos_volta_atual)

                        trechos_volta_atual = {}

                        gap_f, gap_a = self._calcular_gaps(graf.position, graf.iLastTime)
                        if gap_f is not None and gap_a is not None:
                            self.falar(f"O {graf.position - 1}º está a {gap_f:.1f} segundos à frente e o {graf.position + 1}º a {gap_a:.1f} atrás.")
                        elif gap_f is not None:
                            self.falar(f"O {graf.position - 1}º está a {gap_f:.1f} segundos à frente.")
                        elif gap_a is not None:
                            self.falar(f"O {graf.position + 1}º está a {gap_a:.1f} segundos atrás.")

                    ultima_volta = graf.completedLaps

                    if agora - ultimo_aviso_pneu > 60 and graf.completedLaps >= 1:
                        p = phys.wheelsPressure
                        if min(p) < 26.5:
                            self.falar("Atenção, pneu abaixo da janela ideal.")
                            ultimo_aviso_pneu = agora
                        elif max(p) > 27.1:
                            self.falar("Atenção, pneu acima da janela ideal.")
                            ultimo_aviso_pneu = agora

                time.sleep(0.05)

            except (FileNotFoundError, OSError, ValueError):
                physics_shm = fechar_shm(physics_shm)
                graphics_shm = fechar_shm(graphics_shm)
                static_shm = fechar_shm(static_shm)
                arquivo_f, writer, caminho_csv = fechar_csv(arquivo_f, caminho_csv, amostras)
                pista_atual = ""
                sessao_atual = -1
                volta_offset_weekend = 0
                amostras = 0
                amostras_trecho_atual = []
                trechos_volta_atual = {}
                self.root.after(0, lambda: self.lbl_status.configure(text="Aguardando o ACC abrir...", fg="#FFD600"))
                time.sleep(1.5)

        fechar_csv(arquivo_f, caminho_csv, amostras)
        fechar_shm(physics_shm)
        fechar_shm(graphics_shm)
        fechar_shm(static_shm)
        self.log("Sessão encerrada.")

    def abrir_grafico_comparativo(self):
        dados, caminho_usado = carregar_dados_csv_mais_recente()
        if not dados:
            self.log("Sem dados CSV suficientes para gerar o grafico.")
            return

        por_volta = defaultdict(list)
        tempos_volta = defaultdict(int)
        for d in dados:
            por_volta[d["volta"]].append(d)
            if d["tempo_ms"] > tempos_volta[d["volta"]]:
                tempos_volta[d["volta"]] = d["tempo_ms"]

        voltas_validas = [(v, t) for v, t in sorted(tempos_volta.items()) if t > 30000 and len(por_volta[v]) >= 15]
        if not voltas_validas:
            self.log("Complete pelo menos 1 volta valida para ver o grafico.")
            return

        v_melhor, t_melhor = min(voltas_validas, key=lambda x: x[1])
        v_ultima, t_ultima = voltas_validas[-1]
        if v_ultima == v_melhor and len(voltas_validas) >= 2:
            v_ultima, t_ultima = voltas_validas[-2]

        amostras_m = sorted(por_volta[v_melhor], key=lambda x: x["pos"])
        amostras_u = sorted(por_volta[v_ultima], key=lambda x: x["pos"])

        jan = tk.Toplevel(self.root)
        pista_nome = extrair_pista_arquivo(caminho_usado).upper() or "PISTA"
        jan.title(f"Comparativo de Voltas - {pista_nome} (v1.1)")
        jan.geometry("820x560")
        jan.configure(bg="#121212")

        cab = tk.Label(
            jan,
            text=(
                f"Melhor: Volta {v_melhor} ({formatar_tempo(t_melhor)}) [linha solida]   |   "
                f"Comparada: Volta {v_ultima} ({formatar_tempo(t_ultima)}) [linha clara]"
            ),
            font=("Consolas", 10, "bold"), fg="#FFFFFF", bg="#1E1E1E", pady=8
        )
        cab.pack(fill="x", padx=12, pady=(10, 6))

        canvas = tk.Canvas(jan, bg="#1A1A1A", highlightthickness=1, highlightbackground="#333333")
        canvas.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        largura, altura = 796, 480
        margem_esq, margem_dir = 52, 20

        def desenhar_painel(y_top, y_bot, titulo, chave, max_val, cor_m, cor_u):
            canvas.create_text(margem_esq, y_top - 10, text=titulo, anchor="w", fill="#DDDDDD", font=("Consolas", 9, "bold"))
            canvas.create_rectangle(margem_esq, y_top, largura - margem_dir, y_bot, outline="#333333")
            for frac in (0.0, 0.5, 1.0):
                y = y_bot - frac * (y_bot - y_top)
                canvas.create_line(margem_esq, y, largura - margem_dir, y, fill="#2A2A2A")
                val_txt = f"{int(max_val * frac)}"
                canvas.create_text(margem_esq - 6, y, text=val_txt, anchor="e", fill="#888888", font=("Consolas", 8))

            def montar_pontos(lista):
                pts = []
                w_util = (largura - margem_dir) - margem_esq
                h_util = y_bot - y_top
                for a in lista:
                    x = margem_esq + max(0.0, min(1.0, a["pos"])) * w_util
                    v = max(0.0, min(max_val, a[chave]))
                    y = y_bot - (v / max_val) * h_util
                    pts.extend([x, y])
                return pts

            if len(amostras_m) >= 2:
                canvas.create_line(montar_pontos(amostras_m), fill=cor_m, width=2)
            if v_ultima != v_melhor and len(amostras_u) >= 2:
                canvas.create_line(montar_pontos(amostras_u), fill=cor_u, width=1.5, dash=(4, 2))

        max_vel = max(max(a["vel"] for a in amostras_m), max(a["vel"] for a in amostras_u), 200.0)
        desenhar_painel(28, 175, "VELOCIDADE (km/h)", "vel", max_vel, "#00E5FF", "#80D8FF")
        desenhar_painel(205, 315, "ACELERADOR (%)", "gas", 100.0, "#00E676", "#A5D6A7")
        desenhar_painel(345, 455, "FREIO (%)", "brake", 100.0, "#FF5252", "#FFAB91")

        # Eixo X (0% a 100% da pista)
        w_util = (largura - margem_dir) - margem_esq
        for pct in range(0, 101, 10):
            x = margem_esq + (pct / 100.0) * w_util
            canvas.create_text(x, 470, text=f"{pct}%", fill="#888888", font=("Consolas", 8))

    def abrir_engenheiro(self):
        jan = tk.Toplevel(self.root)
        jan.title("Engenheiro de Pista v1.1 - Relatório de Box")
        jan.geometry("660x700")
        jan.configure(bg="#121212")

        barra = tk.Frame(jan, bg="#121212")
        barra.pack(fill="x", padx=12, pady=(10, 0))
        tk.Button(
            barra, text="VER GRAFICO (MELHOR vs ULTIMA)", font=("Segoe UI", 9, "bold"),
            bg="#00C853", fg="#121212", activebackground="#00E676",
            relief="flat", padx=12, pady=6, command=self.abrir_grafico_comparativo, cursor="hand2"
        ).pack(side="left")

        txt = scrolledtext.ScrolledText(
            jan, bg="#1A1A1A", fg="#E0E0E0", font=("Consolas", 10), relief="flat", padx=10, pady=10
        )
        txt.pack(fill="both", expand=True, padx=12, pady=10)
        txt.insert("end", gerar_texto_engenheiro())
        txt.configure(state="disabled")

    def _ao_fechar(self):
        self.rodando = False
        self.fila_voz.put(None)
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = ACCCoachGUI(root)
    root.mainloop()