"""Store track references and daily personal bests."""

import json
from datetime import datetime
from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile

from .app_paths import reference_directory
from .telemetry_analysis import MIN_LAP_MS, format_lap_time
from .track_segments import safe_track_name

# The public JSON format predates the English names used in the domain model.
_HISTORY_FIELDS = {"data": "date", "carro": "car", "melhor_ms": "best_lap_ms", "melhor_str": "best_lap_time"}
_SEGMENT_FIELDS = {
    "tempo_ms": "time_ms",
    "vel_min": "min_speed",
    "vel_med": "average_speed",
    "gas_med": "average_throttle",
    "brake_max": "max_brake",
    "ponto_freio": "brake_position",
    "ponto_gas": "throttle_position",
}


_HISTORY_JSON_KEYS = {internal: stored for stored, internal in _HISTORY_FIELDS.items()}
_SEGMENT_JSON_KEYS = {internal: stored for stored, internal in _SEGMENT_FIELDS.items()}


def _rename_fields(record, names):
    return {names.get(key, key): value for key, value in record.items()}


def _valid_segment(segment):
    for field in ("time_ms", "min_speed", "average_throttle", "tc_pct", "abs_pct", "brake_position"):
        value = segment.get(field, 0)
        if field == "brake_position" and value is None:
            continue
        if not isinstance(value, (int, float)) or not isfinite(value):
            return False
    return segment.get("time_ms", 0) > 0


class ReferenceStore:
    def __init__(self, folder=None):
        self.folder = Path(folder) if folder is not None else reference_directory()

    @property
    def _history_filename(self):
        if (self.folder / "historico.json").is_file() and not (self.folder / "lap_history.json").exists():
            return "historico.json"
        return "lap_history.json"

    def _read(self, name):
        try:
            data = json.loads((self.folder / name).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        if not isinstance(data, dict):
            raise ValueError(f"Formato inválido em {name}")
        return data

    def _save(self, name, data):
        self.folder.mkdir(parents=True, exist_ok=True)
        # The UI can read a report while a lap is being saved.
        temporary_file = NamedTemporaryFile("w", encoding="utf-8", dir=self.folder, delete=False)
        path = Path(temporary_file.name)
        try:
            with temporary_file:
                json.dump(data, temporary_file, ensure_ascii=False, indent=2)
            path.replace(self.folder / name)
        finally:
            path.unlink(missing_ok=True)

    def _read_history(self):
        history = self._read(self._history_filename)
        for entries in history.values():
            if not isinstance(entries, list):
                raise ValueError("Lista de voltas inválida no histórico")
            for index, stored in enumerate(entries):
                if not isinstance(stored, dict):
                    raise ValueError("Volta inválida no histórico")
                entry = _rename_fields(stored, _HISTORY_FIELDS)
                entries[index] = entry
                if not {"date", "car", "best_lap_ms"} <= entry.keys():
                    raise ValueError("Volta incompleta no histórico")
                value = entry["best_lap_ms"]
                if isinstance(value, str) and value.isdecimal():
                    value = int(value)
                if not isinstance(value, int) or value <= 0:
                    raise ValueError("Tempo inválido no histórico")
                entry["best_lap_ms"] = value
        return history

    def history(self):
        try:
            return self._read_history()
        except (OSError, ValueError):
            return {}

    def record_lap(self, track, car, time_ms):
        if not track or time_ms <= MIN_LAP_MS:
            return
        key = safe_track_name(track)
        today = datetime.now().strftime("%Y-%m-%d")
        car = (car or "").strip() or "GT3"
        history = self._read_history()
        entries = history.setdefault(key, [])
        for entry in entries:
            if entry["date"] == today and entry["car"] == car:
                if time_ms >= entry["best_lap_ms"]:
                    return
                break
        else:
            entry = {"date": today, "car": car}
            entries.append(entry)
        entry.update(best_lap_ms=int(time_ms), best_lap_time=format_lap_time(time_ms))
        history[key] = entries[-30:]
        self._save(
            self._history_filename,
            {
                name: [_rename_fields(item, _HISTORY_JSON_KEYS) for item in records]
                for name, records in history.items()
            },
        )

    def load(self, track):
        try:
            data = self._read(f"{safe_track_name(track)}.json")
            best = int(data.get("melhor_tempo_ms", 0))
            if best > MIN_LAP_MS:
                segments = {}
                for index, stored in data.get("trechos", {}).items():
                    if isinstance(stored, dict):
                        segment = _rename_fields(stored, _SEGMENT_FIELDS)
                        if _valid_segment(segment):
                            segments[int(index)] = segment
                return best, segments
        except (OSError, ValueError, TypeError, AttributeError, OverflowError):
            pass
        return 0, {}

    def save(self, track, best, segments):
        self._save(
            f"{safe_track_name(track)}.json",
            {
                "pista": track,
                "melhor_tempo_ms": int(best),
                "melhor_tempo_str": format_lap_time(best),
                "data": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "trechos": {
                    str(index): _rename_fields(segment, _SEGMENT_JSON_KEYS)
                    for index, segment in segments.items()
                },
            },
        )
