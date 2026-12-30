"""Read ACC shared memory. Field types and order determine the binary layout."""

import ctypes
import mmap
import sys
from collections.abc import Callable
from contextlib import ExitStack
from ctypes import wintypes
from dataclasses import dataclass
from threading import Event

FILE_MAP_READ = 0x0004
PHYSICS_MAP = "Local\\acpmf_physics"
GRAPHICS_MAP = "Local\\acpmf_graphics"
STATIC_MAP = "Local\\acpmf_static"

if sys.platform == "win32":
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.OpenFileMappingW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    _kernel32.OpenFileMappingW.restype = wintypes.HANDLE
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


class PhysicsPage(ctypes.Structure):
    _fields_ = [
        ("packet_id", ctypes.c_int32),
        ("gas", ctypes.c_float),
        ("brake", ctypes.c_float),
        ("fuel", ctypes.c_float),
        ("gear", ctypes.c_int32),
        ("rpms", ctypes.c_int32),
        ("steering_angle", ctypes.c_float),
        ("speed_kmh", ctypes.c_float),
        ("velocity", ctypes.c_float * 3),
        ("acceleration_g", ctypes.c_float * 3),
        ("wheel_slip", ctypes.c_float * 4),
        ("wheel_load", ctypes.c_float * 4),
        ("tyre_pressures", ctypes.c_float * 4),
        ("wheel_angular_speed", ctypes.c_float * 4),
        ("tyre_wear", ctypes.c_float * 4),
        ("tyre_dirt_level", ctypes.c_float * 4),
        ("tyre_core_temperature", ctypes.c_float * 4),
        ("camber_rad", ctypes.c_float * 4),
        ("suspension_travel", ctypes.c_float * 4),
        ("drs", ctypes.c_float),
        ("tc", ctypes.c_float),
        ("heading", ctypes.c_float),
        ("pitch", ctypes.c_float),
        ("roll", ctypes.c_float),
        ("center_of_gravity_height", ctypes.c_float),
        ("car_damage", ctypes.c_float * 5),
        ("tyres_out", ctypes.c_int32),
        ("pit_limiter_on", ctypes.c_int32),
        ("abs", ctypes.c_float),
    ]


class GraphicsPage(ctypes.Structure):
    _fields_ = [
        ("packet_id", ctypes.c_int32),
        ("status", ctypes.c_int32),
        ("session", ctypes.c_int32),
        ("current_lap_time", ctypes.c_wchar * 15),
        ("last_lap_time", ctypes.c_wchar * 15),
        ("best_lap_time", ctypes.c_wchar * 15),
        ("split", ctypes.c_wchar * 15),
        ("completed_laps", ctypes.c_int32),
        ("position", ctypes.c_int32),
        ("current_lap_ms", ctypes.c_int32),
        ("last_lap_ms", ctypes.c_int32),
        ("best_lap_ms", ctypes.c_int32),
        ("session_time_left", ctypes.c_float),
        ("distance_traveled", ctypes.c_float),
        ("in_pit", ctypes.c_int32),
        ("current_sector_index", ctypes.c_int32),
        ("last_sector_time", ctypes.c_int32),
        ("lap_count", ctypes.c_int32),
        ("tyre_compound", ctypes.c_wchar * 33),
        ("replay_multiplier", ctypes.c_float),
        ("track_position", ctypes.c_float),
    ]


class StaticPage(ctypes.Structure):
    _fields_ = [
        ("shared_memory_version", ctypes.c_wchar * 15),
        ("game_version", ctypes.c_wchar * 15),
        ("session_count", ctypes.c_int32),
        ("car_count", ctypes.c_int32),
        ("car_model", ctypes.c_wchar * 33),
        ("track", ctypes.c_wchar * 33),
    ]


@dataclass(frozen=True)
class TelemetryFrame:
    physics: PhysicsPage
    graphics: GraphicsPage
    static: StaticPage | None = None

    @property
    def on_track(self) -> bool:
        return self.graphics.status == 2 and self.graphics.in_pit == 0


def shared_memory_exists(name):
    if sys.platform != "win32":
        raise RuntimeError("A telemetria ao vivo do ACC requer Windows.")
    handle = _kernel32.OpenFileMappingW(FILE_MAP_READ, False, name)
    if not handle:
        return False
    _kernel32.CloseHandle(handle)
    return True


def _open_maps(stack, include_static):
    layouts = [(PHYSICS_MAP, PhysicsPage), (GRAPHICS_MAP, GraphicsPage)]
    if include_static:
        layouts.append((STATIC_MAP, StaticPage))
    # On Windows mmap may create missing maps. Wait for ACC to create all of them.
    if not all(shared_memory_exists(name) for name, _ in layouts):
        return None

    maps = []
    for name, layout in layouts:
        handle = mmap.mmap(0, ctypes.sizeof(layout), name, access=mmap.ACCESS_READ)
        maps.append((layout, stack.enter_context(handle)))
    return maps


def poll_telemetry(
    stop: Event,
    process: Callable[[TelemetryFrame], None],
    connection: Callable[[bool], None],
    *,
    include_static: bool = True,
    interval: float = 0.05,
    retry: float = 1.5,
    on_error: Callable[[str], None] = print,
) -> None:
    """Yield independent snapshots and release maps even if opening fails partway."""
    connected = None
    while not stop.is_set():
        with ExitStack() as stack:
            try:
                maps = _open_maps(stack, include_static)
            except (OSError, ValueError):
                maps = None
            if maps:
                connected = True
                connection(True)
                while not stop.is_set():
                    try:
                        frame = TelemetryFrame(
                            *(layout.from_buffer_copy(mapping) for layout, mapping in maps)
                        )
                        process(frame)
                    except (OSError, ValueError) as error:
                        on_error(f"Falha ao processar telemetria: {error}")
                        break
                    stop.wait(interval)
        if not stop.is_set():
            if connected is not False:
                connected = False
                connection(False)
            stop.wait(retry)
