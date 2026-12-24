import ctypes
import mmap
import time
import os

# Estrutura de física do ACC (apenas os campos iniciais necessários para o teste)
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
    ]

# Estrutura de gráficos do ACC (tempo de volta, voltas completadas, etc.)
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
    ]

def formatar_marcha(gear_raw):
    if gear_raw == 0:
        return "R"
    elif gear_raw == 1:
        return "N"
    else:
        return str(gear_raw - 1)

def main():
    print("Aguardando conexão com o Assetto Corsa Competizione...")
    print("(Abra o ACC e entre em uma pista para começar a ler os dados)")
    print("Pressione Ctrl+C para sair.\n")

    physics_shm = None
    graphics_shm = None

    while True:
        try:
            # Tenta abrir a memória compartilhada do ACC em modo SOMENTE LEITURA
            if physics_shm is None:
                physics_shm = mmap.mmap(0, ctypes.sizeof(SPageFilePhysics), "Local\\acpmf_physics", access=mmap.ACCESS_READ)
            if graphics_shm is None:
                graphics_shm = mmap.mmap(0, ctypes.sizeof(SPageFileGraphic), "Local\\acpmf_graphics", access=mmap.ACCESS_READ)

            physics_data = SPageFilePhysics.from_buffer_copy(physics_shm)
            graphics_data = SPageFileGraphic.from_buffer_copy(graphics_shm)

            os.system("cls")
            print("=== ACC COACH - LEITURA AO VIVO ===")
            print(f"Velocidade: {physics_data.speedKmh:6.1f} km/h")
            print(f"Marcha:     {formatar_marcha(physics_data.gear):>6} | RPM: {physics_data.rpms}")
            print(f"Acelerador: {physics_data.gas * 100:6.1f} %")
            print(f"Freio:      {physics_data.brake * 100:6.1f} %")
            print(f"Volante:    {physics_data.steerAngle:6.2f}")
            print(f"Combust.:   {physics_data.fuel:6.1f} L")
            print("-" * 35)
            print(f"Volta atual: {graphics_data.currentTime} | Última: {graphics_data.lastTime} | Melhor: {graphics_data.bestTime}")
            print(f"Voltas completadas: {graphics_data.completedLaps}")
            print("\nPressione Ctrl+C para encerrar.")

            time.sleep(0.1)

        except FileNotFoundError:
            time.sleep(1)
        except KeyboardInterrupt:
            print("\nEncerrando leitura...")
            break
        except Exception as e:
            print(f"Erro na leitura: {e}")
            time.sleep(1)

    if physics_shm:
        physics_shm.close()
    if graphics_shm:
        graphics_shm.close()

if __name__ == "__main__":
    main()