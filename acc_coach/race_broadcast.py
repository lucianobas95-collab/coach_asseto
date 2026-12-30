"""Receive local race updates and estimate gaps between cars."""

import socket
import struct
import threading
import time
from dataclasses import dataclass

from .telemetry_analysis import MIN_LAP_MS

ADDRESS = ("127.0.0.1", 9000)
UPDATE_TIMEOUT = 2.0
MSG_REGISTER = 1
MSG_REALTIME_UPDATE = 2
MSG_REALTIME_CAR_UPDATE = 3


def _pack_string(value):
    return struct.pack("<H", len(value)) + value


def registration_packet(password=b"asd"):
    return (
        struct.pack("<BB", MSG_REGISTER, 4)
        + _pack_string(b"ACC_Coach")
        + _pack_string(password)
        + struct.pack("<i", 250)
        + _pack_string(b"")
    )


@dataclass(frozen=True)
class CarUpdate:
    index: int
    speed: int
    position: int
    spline: float
    laps: int

    @property
    def progress(self):
        return self.laps + self.spline


# Byte offsets for index, speed, position, spline and laps are 1, 20, 22, 28 and 32.
_CAR = struct.Struct("<xH17xHH4xfH")


def parse_car_update(data):
    if len(data) >= _CAR.size and data[0] == MSG_REALTIME_CAR_UPDATE:
        return CarUpdate(*_CAR.unpack_from(data))
    return None


def listen_for_updates(stop, on_car, *, log=None):
    packet = registration_packet()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(UPDATE_TIMEOUT)
        register = True
        while not stop.is_set():
            try:
                if register:
                    sock.sendto(packet, ADDRESS)
                    register = False
                data, _ = sock.recvfrom(4096)
            except TimeoutError:
                if log:
                    log("Aguardando dados do ACC... (verifique se o jogo esta aberto na pista)")
                register = True
                continue
            except OSError:
                register = True
                stop.wait(1)
                continue
            car = parse_car_update(data)
            if car:
                on_car(car)
            elif log and data and data[0] == MSG_REALTIME_UPDATE:
                log("-> Conectado! Recebendo atualizacoes da sessao em tempo real.")


class RaceStandings:
    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._cars = {}
        self._positions = {}
        self._lock = threading.Lock()

    def clear(self):
        with self._lock:
            self._cars.clear()
            self._positions.clear()

    def update(self, car):
        with self._lock:
            # Remove the old position while waiting for other cars to update.
            previous = self._positions.pop(car.index, None)
            if previous is not None:
                del self._cars[previous]
            if car.position <= 0:
                return
            displaced = self._cars.get(car.position)
            if displaced is not None:
                del self._positions[displaced[0].index]
            self._positions[car.index] = car.position
            self._cars[car.position] = (car, self._clock())

    def _progress(self, position, now):
        entry = self._cars.get(position)
        if entry is None or now - entry[1] >= UPDATE_TIMEOUT:
            return None
        return entry[0].progress

    def gaps(self, position, lap_ms):
        seconds = lap_ms / 1000 if lap_ms > MIN_LAP_MS else 110.0
        with self._lock:
            now = self._clock()
            me = self._progress(position, now)
            ahead = self._progress(position - 1, now)
            behind = self._progress(position + 1, now)
        if me is None:
            return None, None
        front = (ahead - me) * seconds if ahead is not None and ahead > me else None
        back = (me - behind) * seconds if behind is not None and behind < me else None
        return front, back
