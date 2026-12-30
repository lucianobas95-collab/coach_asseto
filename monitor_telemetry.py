"""Monitor ACC shared memory."""

import os
from threading import Event

from acc_coach.shared_memory import poll_telemetry


def format_gear(gear_raw):
    if gear_raw == 0:
        return "R"
    elif gear_raw == 1:
        return "N"
    else:
        return str(gear_raw - 1)


def display(frame):
    physics_data, graphics_data = frame.physics, frame.graphics
    os.system("cls")
    print("=== ACC COACH - LEITURA AO VIVO ===")
    print(f"Velocidade: {physics_data.speed_kmh:6.1f} km/h")
    print(f"Marcha:     {format_gear(physics_data.gear):>6} | RPM: {physics_data.rpms}")
    print(f"Acelerador: {physics_data.gas * 100:6.1f} %")
    print(f"Freio:      {physics_data.brake * 100:6.1f} %")
    print(f"Volante:    {physics_data.steering_angle:6.2f}")
    print(f"Combust.:   {physics_data.fuel:6.1f} L")
    print("-" * 35)
    print(
        f"Volta atual: {graphics_data.current_lap_time} | Última: {graphics_data.last_lap_time} | Melhor: {graphics_data.best_lap_time}"
    )
    print(f"Voltas completadas: {graphics_data.completed_laps}")
    print("\nPressione Ctrl+C para encerrar.")


def main():
    print("Aguardando conexão com o Assetto Corsa Competizione...")
    print("(Abra o ACC e entre em uma pista para começar a ler os dados)")
    print("Pressione Ctrl+C para sair.\n")
    try:
        poll_telemetry(
            Event(), display, lambda connected: None, include_static=False, interval=0.1, retry=1.0
        )
    except KeyboardInterrupt:
        print("\nEncerrando leitura...")


if __name__ == "__main__":
    main()
