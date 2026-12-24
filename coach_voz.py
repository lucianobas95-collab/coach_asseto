import ctypes
from ctypes import wintypes
import mmap
import time
import subprocess
import threading
import queue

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

fila_voz = queue.Queue()
banana


def worker_voz():
    while True:
        texto = fila_voz.get()
        if texto is None:
            break
        print(f"[COACH] {texto}")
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

def obter_nomes_trechos(nome_pista):
    chave = nome_pista.lower().strip()
    for pista, nomes in MAPA_PISTAS.items():
        if pista in chave:
            return nomes
    return NOMES_GENERICOS

def main():
    t = threading.Thread(target=worker_voz, daemon=True)
    t.start()

    print("=== ACC COACH POR VOZ INICIADO ===")
    print("Aguardando o ACC abrir... (Pressione Ctrl+C para sair)\n")
    falar("Coach de pista iniciado. Aguardando o jogo.")

    physics_shm = None
    graphics_shm = None
    static_shm = None
    aguardando_exibido = False

    pista_atual = ""
    nomes_trechos = NOMES_GENERICOS
    ultima_volta = -1
    ultimo_trecho = -1
    inicio_trecho_ms = 0
    tempos_ref_trecho = {}
    ultimo_aviso_pneu = 0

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

                # Detecta troca de pista e reseta automaticamente os tempos de referência
                pista_lida = stat.track.strip()
                if pista_lida and pista_lida != pista_atual:
                    pista_atual = pista_lida
                    nomes_trechos = obter_nomes_trechos(pista_atual)
                    tempos_ref_trecho = {}
                    ultimo_trecho = -1
                    ultima_volta = -1
                    print(f"\nPista detectada: {pista_atual} ({stat.carModel.strip()})")
                    falar(f"Pista carregada: {pista_atual.replace('_', ' ')}.")

                if graf.status == 2 and graf.isInPit == 0:
                    agora = time.time()

                    # 1. Aviso ao fechar uma volta
                    if ultima_volta != -1 and graf.completedLaps > ultima_volta and graf.iLastTime > 0:
                        seg = graf.iLastTime / 1000
                        mins = int(seg // 60)
                        resto = seg % 60
                        falar(f"Volta {graf.completedLaps}. {mins} e {resto:.1f}.")

                    ultima_volta = graf.completedLaps

                    # 2. Comparação de tempo trecho a trecho (10 trechos)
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

                    # 3. Alerta de pressão dos pneus (janela ideal 26.0 a 27.0 psi) - a cada 60s
                    if agora - ultimo_aviso_pneu > 60 and graf.completedLaps >= 1:
                        p = phys.wheelsPressure
                        if min(p) < 25.8:
                            falar("Atenção, pneu abaixo de vinte e seis.")
                            ultimo_aviso_pneu = agora
                        elif max(p) > 27.3:
                            falar("Atenção, pneu acima de vinte e sete vírgula três.")
                            ultimo_aviso_pneu = agora

                time.sleep(0.1)

            except (FileNotFoundError, OSError, ValueError):
                physics_shm = None
                graphics_shm = None
                static_shm = None
                time.sleep(1.5)

    except KeyboardInterrupt:
        print("\nEncerrando Coach por Voz...")

if __name__ == "__main__":
    main()