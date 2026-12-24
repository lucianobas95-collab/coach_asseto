import ctypes
from ctypes import wintypes
import mmap
import time
import csv
import os
import sys
import subprocess
import threading
import queue
from datetime import datetime

FILE_MAP_READ = 0x0004
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.OpenFileMappingW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.OpenFileMappingW.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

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

fila_voz = queue.Queue()

def worker_voz():
    while True:
        texto = fila_voz.get()
        if texto is None:
            break
        print(f"\n[COACH] {texto}")
        cmd = (
            'Add-Type -AssemblyName System.Speech; '
            '$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; '
            f'$s.Rate = 1; $s.Speak("{texto}")'
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", cmd], creationflags=0x08000000)
        fila_voz.task_done()

def falar(texto):
    if fila_voz.qsize() < 2:
        fila_voz.put(texto)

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

NOMES_GENERICOS = [
    "trecho 1", "trecho 2", "trecho 3", "trecho 4", "trecho 5",
    "trecho 6", "trecho 7", "trecho 8", "trecho 9", "trecho 10"
]

MAPA_PISTAS = {
    "monza": [
        "reta principal", "Retifilo", "Curva Grande", "Roggia", "Lesmo 1",
        "Lesmo 2", "reta Serraglio", "Ascari", "reta oposta", "Parabolica"
    ],
    "spa": [
        "La Source", "Eau Rouge e Raidillon", "reta Kemmel", "Les Combes",
        "Bruxelles", "Pouhon", "Campus", "Stavelot", "Blanchimont", "Bus Stop"
    ],
    "brands_hatch": [
        "Paddock Hill", "Druids", "Graham Hill", "Surtees", "reta Pilgrim",
        "Hawthorn", "Westfield", "Dingle Dell", "Sheene e Stirlings", "Clark"
    ],
    "silverstone": [
        "Abbey e Farm", "Village", "The Loop", "reta Wellington", "Brooklands e Luffield",
        "Copse", "Maggotts e Becketts", "reta Hangar", "Stowe", "Vale e Club"
    ],
    "paul_ricard": [
        "reta principal", "chicane Verrerie", "Hotel", "reta Mistral", "chicane Mistral",
        "Signes", "Beausset", "Bendor", "Du Pont", "Virage du Pont"
    ],
    "misano": [
        "Variante del Parco", "Rio", "Quercia", "Tramonto", "Curvone",
        "Carro", "Misano 1", "Misano 2", "setor final", "reta dos boxes"
    ],
    "zandvoort": [
        "Tarzan", "Gerlach e Hugenholtz", "Hunzerug e Rob Slotemaker", "Scheivlak",
        "Masters", "Renault", "Hans Ernst", "Kumho", "Arie Luyendyk", "reta principal"
    ],
    "hungaroring": [
        "Curva 1", "Curva 2 e 3", "Curva 4", "Curva 5", "chicane 6 e 7",
        "Curva 8 e 9", "Curva 11", "Curva 12", "Curva 13", "Curva 14"
    ],
    "nurburgring": [
        "Mercedes Arena", "Curva 4 e 5", "Ford Kurve", "Dunlop Kehre", "Schumacher S",
        "Kurzanbindung", "Bit Kurve", "NGK Chicane", "Coca Cola Kurve", "reta principal"
    ],
    "barcelona": [
        "Elf", "Renault", "Repsol", "Seat", "curva 7 e 8",
        "Campsa", "reta oposta", "La Caixa", "Banc Sabadell", "setor final"
    ],
}

CABECALHO_CSV = [
    "volta", "posicao_pista_0_1", "tempo_volta_ms",
    "velocidade_kmh", "marcha", "rpm",
    "acelerador", "freio", "volante",
    "tc_ativo", "abs_ativo",
    "pressao_fl", "pressao_fr", "pressao_rl", "pressao_rr",
    "temp_fl", "temp_fr", "temp_rl", "temp_rr"
]

def obter_nomes_trechos(nome_pista):
    chave = nome_pista.lower().strip()
    for pista, nomes in MAPA_PISTAS.items():
        if pista in chave:
            return nomes
    return NOMES_GENERICOS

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
    caminho = os.path.join(pasta_logs, f"sessao_{pista_limpa}_{timestamp}.csv")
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
                os.remove(caminho)  # Não deixa arquivo vazio se você só passou pelo menu
            except Exception:
                pass
    return None, None, None

def main():
    t = threading.Thread(target=worker_voz, daemon=True)
    t.start()

    pasta_logs = os.path.join(pasta_base(), "voltas")
    os.makedirs(pasta_logs, exist_ok=True)

    print("=== ACC COACH + GRAVADOR (SESSÃO AUTOMÁTICA) ===")
    print(f"Pasta de logs: {pasta_logs}")
    print("Pode deixar aberto ANTES do jogo. Cada pista ou nova sessão cria um CSV novo!")
    print("Feche a janela ou aperte Ctrl+C para sair.\n")
    falar("Coach de pista iniciado. Aguardando o jogo.")

    physics_shm = None
    graphics_shm = None
    static_shm = None
    aguardando_exibido = False

    arquivo_f = None
    writer = None
    caminho_csv = None
    amostras = 0

    pista_atual = ""
    sessao_atual = -1
    nomes_trechos = NOMES_GENERICOS
    ultima_volta = -1
    ultimo_trecho = -1
    inicio_trecho_ms = 0
    tempos_ref_trecho = {}
    ultimo_aviso_pneu = 0
    ultimo_packet = -1

    try:
        while True:
            try:
                if physics_shm is None or graphics_shm is None or static_shm is None:
                    if not (
                        memoria_acc_existe("Local\\acpmf_physics")
                        and memoria_acc_existe("Local\\acpmf_graphics")
                        and memoria_acc_existe("Local\\acpmf_static")
                    ):
                        if not aguardando_exibido:
                            print("\rAguardando o ACC abrir e carregar a pista...", end="")
                            aguardando_exibido = True
                        time.sleep(1.5)
                        continue

                    physics_shm = mmap.mmap(0, ctypes.sizeof(SPageFilePhysics), "Local\\acpmf_physics", access=mmap.ACCESS_READ)
                    graphics_shm = mmap.mmap(0, ctypes.sizeof(SPageFileGraphic), "Local\\acpmf_graphics", access=mmap.ACCESS_READ)
                    static_shm = mmap.mmap(0, ctypes.sizeof(SPageFileStatic), "Local\\acpmf_static", access=mmap.ACCESS_READ)
                    print("\nConectado ao ACC!")
                    falar("Conectado. Boa sessão.")
                    aguardando_exibido = False

                phys = SPageFilePhysics.from_buffer_copy(physics_shm)
                graf = SPageFileGraphic.from_buffer_copy(graphics_shm)
                stat = SPageFileStatic.from_buffer_copy(static_shm)

                pista_lida = stat.track.strip()
                nova_sessao = False

                # 1. Trocou de pista
                if pista_lida and pista_lida != pista_atual:
                    nova_sessao = True
                # 2. Trocou o tipo de sessão (Treino / Quali / Corrida)
                elif sessao_atual != -1 and graf.session != sessao_atual:
                    nova_sessao = True
                # 3. Reiniciou ou entrou em nova corrida na mesma pista (voltas caíram para 0)
                elif ultima_volta > 0 and graf.completedLaps == 0:
                    nova_sessao = True

                if nova_sessao and pista_lida:
                    arquivo_f, writer, caminho_csv = fechar_csv(arquivo_f, caminho_csv, amostras)
                    pista_atual = pista_lida
                    sessao_atual = graf.session
                    nomes_trechos = obter_nomes_trechos(pista_atual)
                    tempos_ref_trecho = {}
                    ultimo_trecho = -1
                    ultima_volta = -1
                    ultimo_packet = -1
                    amostras = 0
                    arquivo_f, writer, caminho_csv = abrir_novo_csv(pasta_logs, pista_atual)
                    print(f"\nNova sessão detectada! Pista: {pista_atual} | CSV: {os.path.basename(caminho_csv)}")
                    falar(f"Nova sessão em {pista_atual.replace('_', ' ')}.")

                if graf.status == 2 and graf.isInPit == 0 and writer is not None:
                    agora = time.time()

                    # Gravação CSV
                    if phys.packetId != ultimo_packet:
                        ultimo_packet = phys.packetId
                        writer.writerow([
                            graf.completedLaps + 1,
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
                        ])
                        amostras += 1
                        if amostras % 20 == 0:
                            arquivo_f.flush()
                            print(f"\r[{pista_atual}] Volta {graf.completedLaps + 1} | {graf.currentTime} | Pos: {graf.normalizedCarPosition*100:5.1f}% | Registros: {amostras}", end="")

                    # Aviso de tempo de volta
                    if ultima_volta != -1 and graf.completedLaps > ultima_volta and graf.iLastTime > 0:
                        seg = graf.iLastTime / 1000
                        mins = int(seg // 60)
                        resto = seg % 60
                        falar(f"Volta {graf.completedLaps}. {mins} e {resto:.1f}.")
                    ultima_volta = graf.completedLaps

                    # Comparação de tempo por trecho
                    trecho_atual = min(int(graf.normalizedCarPosition * 10), 9)
                    if ultimo_trecho != -1 and trecho_atual != ultimo_trecho:
                        tempo_trecho_ms = graf.iCurrentTime - inicio_trecho_ms
                        if 1000 < tempo_trecho_ms < 30000:
                            if ultimo_trecho not in tempos_ref_trecho:
                                tempos_ref_trecho[ultimo_trecho] = tempo_trecho_ms
                            else:
                                diff_s = (tempo_trecho_ms - tempos_ref_trecho[ultimo_trecho]) / 1000
                                if diff_s >= 0.25:
                                    falar(f"Perdeu {diff_s:.1f} segundos em {nomes_trechos[ultimo_trecho]}.")
                                elif diff_s <= -0.25:
                                    falar(f"Ganhou {abs(diff_s):.1f} segundos em {nomes_trechos[ultimo_trecho]}.")
                                    tempos_ref_trecho[ultimo_trecho] = tempo_trecho_ms
                        inicio_trecho_ms = graf.iCurrentTime

                    if ultimo_trecho == -1:
                        inicio_trecho_ms = graf.iCurrentTime
                    ultimo_trecho = trecho_atual

                    # Alerta de pressão dos pneus
                    if agora - ultimo_aviso_pneu > 60 and graf.completedLaps >= 1:
                        p = phys.wheelsPressure
                        if min(p) < 25.8:
                            falar("Atenção, pneu abaixo de vinte e seis.")
                            ultimo_aviso_pneu = agora
                        elif max(p) > 27.3:
                            falar("Atenção, pneu acima de vinte e sete vírgula três.")
                            ultimo_aviso_pneu = agora

                time.sleep(0.05)

            except (FileNotFoundError, OSError, ValueError):
                physics_shm = fechar_shm(physics_shm)
                graphics_shm = fechar_shm(graphics_shm)
                static_shm = fechar_shm(static_shm)
                arquivo_f, writer, caminho_csv = fechar_csv(arquivo_f, caminho_csv, amostras)
                pista_atual = ""
                sessao_atual = -1
                amostras = 0
                if not aguardando_exibido:
                    print("\rAguardando o ACC abrir e carregar a pista...", end="")
                    aguardando_exibido = True
                time.sleep(1.5)

    except KeyboardInterrupt:
        print(f"\n\nSessão encerrada! {amostras} registros salvos.")

    fechar_csv(arquivo_f, caminho_csv, amostras)
    fechar_shm(physics_shm)
    fechar_shm(graphics_shm)
    fechar_shm(static_shm)

if __name__ == "__main__":
    main()