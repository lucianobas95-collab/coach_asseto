"""Monitor the ACC Broadcasting API."""

from threading import Event

from acc_coach.race_broadcast import ADDRESS, listen_for_updates


def display(car):
    print(
        f"Carro #{car.index:02d} | Pos: {car.position:2d} | Volta: {car.laps:2d} | "
        f"Spline: {car.spline:.3f} | {car.speed:3d} km/h"
    )


def main():
    print(f"Conectando ao ACC na porta {ADDRESS[1]}...")
    try:
        listen_for_updates(Event(), display, log=print)
    except KeyboardInterrupt:
        print("\nTeste encerrado.")


if __name__ == "__main__":
    main()
