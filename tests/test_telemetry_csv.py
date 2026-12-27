import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from acc_coach.telemetry_csv import (
    CSV_HEADER,
    find_session_files,
    read_lap_samples,
    read_latest_session,
    read_race_samples,
    telemetry_row,
    track_from_filename,
)


class TelemetryCsvTests(unittest.TestCase):
    def test_session_files(self):
        with TemporaryDirectory() as root:
            self.assertEqual(find_session_files(root), [])
            old = Path(root, "voltas", "sessao_a.csv")
            new = Path(root, "dist", "laps", "session_b.csv")
            for path in (old, new):
                path.parent.mkdir(parents=True)
                path.write_text("volta;rpm\n1;6000\n", encoding="utf-8")
            os.utime(old, (1000000000, 1000000000))
            old.with_name("other.csv").write_text("other", encoding="utf-8")
            new.with_name("session_empty.csv").touch()
            self.assertEqual(find_session_files(root), [str(new), str(old)])

    def test_timestamp_is_not_a_track(self):
        self.assertEqual(track_from_filename("session_20261218_201017.csv"), "")
        self.assertEqual(track_from_filename("session_brands_hatch_20261218_201017.csv"), "brands_hatch")
        self.assertEqual(track_from_filename("sessao_20261218_201017.csv"), "")
        self.assertEqual(track_from_filename("weekend_brands_hatch_20261218_201017-2.csv"), "brands_hatch")
        self.assertEqual(track_from_filename("sessao_brands_hatch.csv"), "brands_hatch")

    def test_bom_reordered_columns_and_non_finite_numbers(self):
        with TemporaryDirectory() as root:
            path = Path(root, "sessao_x.csv")
            header = list(reversed(CSV_HEADER))
            good = "2;0.12;45000;123;3;6000;10;0;0;0;1;26;26;26;26;85;85;85;85"
            lines = [";".join(header)]
            for row in [good, good.replace("123", "nan"), good.replace(";85;", ";inf;")]:
                lines.append(";".join(reversed(row.split(";"))))
            path.write_text("\n".join(lines), encoding="utf-8-sig")
            data = read_race_samples(path)
            self.assertEqual(len(data), 1)
            self.assertEqual(data[0]["track_position"], 0.12)
            self.assertIsNone(data[0]["fuel"])

    def test_analyzer_skips_header_only_files_and_accepts_missing_temperatures(self):
        with TemporaryDirectory() as root:
            folder = Path(root, "voltas")
            folder.mkdir()
            path = folder / "session_old.csv"
            header = ";".join(CSV_HEADER[:-4])
            path.write_text(header + "\n2;0.12;45000;123;3;6000;10;0;0;0;1;26;26;26;26", encoding="utf-8")
            os.utime(path, (1000000000, 1000000000))
            (folder / "session_new.csv").write_text(header, encoding="utf-8")
            samples, chosen = read_latest_session(root=root, read=read_lap_samples)
            self.assertEqual(chosen, str(path))
            self.assertEqual(samples[0]["pressure_fl"], 26)

    def test_telemetry_columns(self):
        graphics = SimpleNamespace(completed_laps=2, track_position=0.12345, current_lap_ms=4567)
        physics = SimpleNamespace(
            speed_kmh=121.23,
            gear=4,
            rpms=6000,
            gas=0.8,
            brake=0.1,
            steering_angle=0.1234,
            tc=1,
            abs=0,
            tyre_pressures=[25, 26, 27, 28],
            tyre_core_temperature=[80, 81, 82, 83],
        )
        row = telemetry_row(physics, graphics)
        self.assertEqual(len(row), len(CSV_HEADER))
        self.assertEqual(
            row, [3, 0.1235, 4567, 121.2, 3, 6000, 80, 10, 0.123, 1, 0, 25, 26, 27, 28, 80, 81, 82, 83]
        )
