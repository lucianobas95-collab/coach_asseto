"""Read and record session and race weekend telemetry."""

import csv
import re
from datetime import datetime
from itertools import count
from math import isfinite
from pathlib import Path
from stat import S_ISREG

from .app_paths import LAP_FOLDER, LEGACY_LAP_FOLDER, app_directory
from .track_segments import safe_track_name

# Keep the on-disk column names compatible with existing recordings.
CSV_HEADER = [
    "volta",
    "posicao_pista_0_1",
    "tempo_volta_ms",
    "velocidade_kmh",
    "marcha",
    "rpm",
    "acelerador",
    "freio",
    "volante",
    "tc_ativo",
    "abs_ativo",
    "pressao_fl",
    "pressao_fr",
    "pressao_rl",
    "pressao_rr",
    "temp_fl",
    "temp_fr",
    "temp_rl",
    "temp_rr",
]
WHEELS = ("fl", "fr", "rl", "rr")
WEEKEND_HEADER = [*CSV_HEADER, "combustivel_l", *(f"slip_{wheel}" for wheel in WHEELS)]
FLUSH_EVERY = 20


def telemetry_row(physics, graphics, *, weekend=False, lap_offset=0):
    row = [
        lap_offset + graphics.completed_laps + 1,
        round(graphics.track_position, 4),
        graphics.current_lap_ms,
        round(physics.speed_kmh, 1),
        physics.gear - 1,
        physics.rpms,
        round(physics.gas * 100, 1),
        round(physics.brake * 100, 1),
        round(physics.steering_angle, 3),
        round(physics.tc, 2),
        round(physics.abs, 2),
        *(round(physics.tyre_pressures[index], 2) for index in range(4)),
        *(round(physics.tyre_core_temperature[index], 1) for index in range(4)),
    ]
    if weekend:
        row.append(round(physics.fuel, 2))
        row.extend(round(slip, 3) for slip in physics.wheel_slip)
    return row


class TelemetryRecorder:
    """Write one file at a time. Standalone recordings omit the track name."""

    def __init__(self, folder, *, weekend=False):
        self.folder = Path(folder)
        self.weekend = weekend
        self.path = None
        self._file = None
        self._writer = None
        self.count = 0
        self.reset_packets()

    def start(self, track=None):
        self.close()
        self.folder.mkdir(parents=True, exist_ok=True)
        prefix = "weekend" if self.weekend else "session"
        if track is not None:
            prefix += "_" + safe_track_name(track)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        # Exclusive creation prevents concurrent recorders from overwriting a file.
        for attempt in count():
            suffix = f"-{attempt}" if attempt else ""
            self.path = self.folder / f"{prefix}_{stamp}{suffix}.csv"
            try:
                self._file = self.path.open("x", newline="", encoding="utf-8")
                break
            except FileExistsError:
                continue
        self.count = 0
        self.reset_packets()
        self._writer = csv.writer(self._file, delimiter=";")
        self._writer.writerow(WEEKEND_HEADER if self.weekend else CSV_HEADER)

    def reset_packets(self):
        self._last_packet = -1

    def record(self, frame, lap_offset=0) -> bool:
        if not self._writer or not frame.on_track or frame.physics.packet_id == self._last_packet:
            return False
        self._writer.writerow(
            telemetry_row(frame.physics, frame.graphics, weekend=self.weekend, lap_offset=lap_offset)
        )
        self._last_packet = frame.physics.packet_id
        self.count += 1
        if self.count % FLUSH_EVERY == 0:
            self._file.flush()
        return True

    def close(self):
        if self._file is not None:
            self._file.close()
            self._file = self._writer = None
            if not self.count:
                self.path.unlink(missing_ok=True)


def find_session_files(root=None, *, include_weekends=False):
    """Preserve search priorities when files have identical timestamps."""
    base = Path(root) if root is not None else app_directory()
    roots = [base, base / "dist", base.parent] if include_weekends else [base / "dist", base]
    folders = [root / name for root in roots for name in (LAP_FOLDER, LEGACY_LAP_FOLDER)]
    patterns = ["session_*.csv", "sessao_*.csv"]
    if include_weekends:
        patterns.insert(0, "weekend_*.csv")
    paths = {}
    for folder in folders:
        for pattern in patterns:
            for path in folder.glob(pattern):
                try:
                    stat = path.stat()
                except OSError:
                    continue  # The recorder may have discarded an empty session.
                if stat.st_size and S_ISREG(stat.st_mode):
                    paths[str(path)] = stat.st_mtime
    return sorted(paths, key=paths.get, reverse=True)


def track_from_filename(csv_path):
    name = Path(csv_path).stem.lower()
    for prefix in ("weekend_", "session_", "sessao_"):
        if name.startswith(prefix):
            # Standalone recordings only include a timestamp.
            return re.sub(r"(?:^|_)\d{8}_\d{6}(?:-\d+)?$", "", name.removeprefix(prefix))
    return ""


# Resolve the numeric columns once per CSV, regardless of header order.
_PRESSURES = {f"pressao_{wheel}": f"pressure_{wheel}" for wheel in WHEELS}
_TEMPERATURES = {f"temp_{wheel}": f"temperature_{wheel}" for wheel in WHEELS}
_PEDALS = {"acelerador": "gas", "freio": "brake"}
_COMMON = {"velocidade_kmh": "speed", "tc_ativo": "tc", "abs_ativo": "abs", **_PRESSURES}
_SETUP = {**_COMMON, **_TEMPERATURES, **_PEDALS}
_RACE = {**_COMMON, **_TEMPERATURES}
_LAP = {**_COMMON, **_PEDALS, "posicao_pista_0_1": "track_position"}
_RACE_EXTRAS = {
    **_PEDALS,
    "volante": "steer",
    "combustivel_l": "fuel",
    **{f"slip_{wheel}": f"slip_{wheel}" for wheel in WHEELS},
}


def _optional(row, index):
    try:
        value = float(row[index])
    except (ValueError, IndexError):
        return None
    return value if isfinite(value) else None


def _read_samples(path, required, optional, defaults):
    with open(path, encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, delimiter=";")
        columns = {name: i for i, name in enumerate(next(rows, ()))}
        if "volta" not in columns or required.keys() - columns.keys():
            return

        lap_index = columns["volta"]
        time_index = columns.get("tempo_volta_ms")
        fields = [(columns[name], key) for name, key in required.items()]
        extras = [(columns[name], key) for name, key in optional.items() if name in columns]
        for row in rows:
            try:
                sample = {key: float(row[i]) for i, key in fields}
                if not all(map(isfinite, sample.values())):
                    continue
                sample["lap"] = int(row[lap_index])
                sample["time_ms"] = int(float(row[time_index])) if time_index is not None else 0
            except (ValueError, IndexError, OverflowError):
                continue  # An active recording may end with a partial row.
            sample.update(defaults)
            for i, key in extras:
                value = _optional(row, i)
                if value is not None:
                    sample[key] = value
            yield sample


def read_lap_samples(path):
    # Older recordings may lack tyre temperatures.
    return list(_read_samples(path, _LAP, {}, {}))


def read_setup_data(csv_path):
    extras = {
        "posicao_pista_0_1": "track_position",
        "volante": "steer",
        "temp_ar": "air_temperature",
        "temp_pista": "track_temperature",
    }
    return list(_read_samples(csv_path, _SETUP, extras, {"steer": 0.0}))


def read_race_samples(path):
    defaults = dict.fromkeys(_RACE_EXTRAS.values())
    defaults.update(gas=0.0, brake=0.0, steer=0.0)
    extras = {"posicao_pista_0_1": "track_position", **_RACE_EXTRAS}
    return [
        sample
        for sample in _read_samples(path, _RACE, extras, defaults)
        if sample["speed"] >= 80 and all(20 <= sample[key] <= 32 for key in _PRESSURES.values())
    ]


def read_latest_session(*, include_weekends=False, root=None, read=None):
    if read is None:
        read = read_race_samples if include_weekends else read_setup_data
    for path in find_session_files(root, include_weekends=include_weekends):
        try:
            data = read(path)
        except (OSError, UnicodeError, csv.Error):
            continue
        if data:
            return data, path
    return [], None
