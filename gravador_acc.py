import ctypes
from ctypes import wintypes
import mmap
import time
import csv
import os
from datetime import datetime

# Verifica no Windows se a memória do ACC JÁ EXISTE (sem criar nada antes do jogo!)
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

def fechar_shm(shm):
    if shm is not None:
        try:
            shm.close()
        except Exception:
            pass
    return None

def main():
    pasta_logs = os.path.join(os.getcwd(), "voltas")
    os.makedirs(pasta_logs, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    arquivo_csv = os.path.join(pasta_logs, f"sessao_{timestamp}.csv")

    print(f"Arquivo de saída: {arquivo_csv}")
    print("Agora é 100% seguro abrir ANTES do jogo — ele só conecta depois que o ACC criar os dados.")
    print("Pressione Ctrl+C para parar e salvar.\n")

    physics_shm = None
    graphics_shm = None
    ultimo_packet = -1
    amostras = 0
    aguardando_exibido = False

    with open(arquivo_csv, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow([
            "volta", "posicao_pista_0_1", "tempo_volta_ms",
            "velocidade_kmh", "marcha", "rpm",
            "acelerador", "freio", "volante",
            "tc_ativo", "abs_ativo",
            "pressao_fl", "pressao_fr", "pressao_rl", "pressao_rr",
            "temp_fl", "temp_fr", "temp_rl", "temp_rr"
        ])

        try:
            while True:
                try:
                    if physics_shm is None or graphics_shm is None:
                        if not (memoria_acc_existe("Local\\acpmf_physics") and memoria_acc_existe("Local\\acpmf_graphics")):
                            if not aguardando_exibido:
                                print("\rAguardando o ACC abrir e carregar a pista...", end="")
                                aguardando_exibido = True
                            time.sleep(1.5)
                            continue

                        physics_shm = mmap.mmap(0, ctypes.sizeof(SPageFilePhysics), "Local\\acpmf_physics", access=mmap.ACCESS_READ)
                        graphics_shm = mmap.mmap(0, ctypes.sizeof(SPageFileGraphic), "Local\\acpmf_graphics", access=mmap.ACCESS_READ)
                        print("\nConectado ao ACC! Aguardando você entrar na pista...")
                        aguardando_exibido = False

                    phys = SPageFilePhysics.from_buffer_copy(physics_shm)
                    graf = SPageFileGraphic.from_buffer_copy(graphics_shm)

                    if graf.status == 2 and graf.isInPit == 0 and phys.packetId != ultimo_packet:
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
                            f.flush()
                            print(f"\rVolta {graf.completedLaps + 1} | {graf.currentTime} | Pos: {graf.normalizedCarPosition*100:5.1f}% | Registros: {amostras}", end="")
                    elif graf.status != 2:
                        print(f"\rNo menu/box — aguardando pista... (Registros salvos: {amostras})", end="")

                    time.sleep(0.05)

                except (FileNotFoundError, OSError, ValueError):
                    physics_shm = fechar_shm(physics_shm)
                    graphics_shm = fechar_shm(graphics_shm)
                    if not aguardando_exibido:
                        print("\rAguardando o ACC abrir e carregar a pista...", end="")
                        aguardando_exibido = True
                    time.sleep(1.5)

        except KeyboardInterrupt:
            print(f"\n\nSessão encerrada! {amostras} registros salvos em {arquivo_csv}")

    fechar_shm(physics_shm)
    fechar_shm(graphics_shm)

if __name__ == "__main__":
    main()