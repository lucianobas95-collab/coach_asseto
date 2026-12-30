import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from acc_coach.pit_report import prepare_pit_report, render_pit_report
from acc_coach.reference_store import ReferenceStore
from acc_coach.telemetry_analysis import (
    LapAnalysis,
    analyze_segments,
    diagnose_tyre_pressure,
    format_lap_time,
)
from acc_coach.telemetry_csv import CSV_HEADER, read_latest_session, read_race_samples, track_from_filename


class TelemetryAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.folder = self.root / "laps"
        self.folder.mkdir()

    def test_legacy_rows_and_recovery_from_truncated_session(self):
        valid = self.folder / "sessao_brands_hatch_20261221_123456.csv"
        header = ";".join(CSV_HEADER)
        row = "2;0.12;45000;123;3;6000;10;0;0;0;1;26;26;26;26;85;85;85;85"
        valid.write_text(f"{header}\n{row}\n2;0.25;0\n", encoding="utf-8")
        os.utime(valid, (1000000000, 1000000000))
        recent = self.folder / "weekend_monza_20261221_123556.csv"
        recent.write_text(f"{header}\n2;0.2;10000\n", encoding="utf-8")
        samples, path = read_latest_session(root=self.root, include_weekends=True)
        self.assertEqual(path, str(valid))
        self.assertEqual(len(samples), 1)
        self.assertIsNone(samples[0]["fuel"])
        self.assertIsNone(samples[0]["slip_rr"])
        self.assertEqual(track_from_filename(path), "brands_hatch")
        report = render_pit_report(LapAnalysis(samples), path, {}).text
        self.assertIn("Melhor    : --:--.---", report)
        self.assertIn("Complete uma volta valida para medir o consumo", report)
        self.assertIn("Sem dados de wheelSlip", report)

    def test_weekend_filters_by_speed_and_pressure(self):
        path = self.folder / "weekend_monza_20261221_123456.csv"
        lines = [";".join(CSV_HEADER)]
        for speed, psi in [(79, 26), (80, 20), (90, 32), (100, 33)]:
            lines.append(f"1;0.2;5000;{speed};3;5000;0;0;0;0;0;{psi};26;26;26;90;90;90;90")
        path.write_text("\n".join(lines), encoding="utf-8")
        self.assertEqual([sample["speed"] for sample in read_race_samples(path)], [80, 90])
        self.assertEqual(read_latest_session(root=self.root), ([], None))

    def test_different_warmup_and_comparison_rules(self):
        samples = [
            {"lap": lap, "time_ms": time_ms, "track_position": pos / 20, "speed": 150, "gas": 50, "brake": 0}
            for lap, time_ms in [(1, 112000), (2, 114000), (3, 110000), (4, 30000)]
            for pos in range(20)
        ]
        analysis = LapAnalysis(samples)
        for skip in (1, 2):
            warm = analysis.warm_samples(skip)
            self.assertEqual(warm[0]["lap"], skip + 1)
        best, other = analysis.comparison()
        self.assertEqual((best.number, best.time_ms), (3, 110000))
        self.assertEqual((other.number, other.time_ms), (2, 114000))
        self.assertEqual(best.positions[0], 0)

    def test_lap_timer_resets_and_partial_laps(self):
        def run(number, duration, start=0, end=1):
            return [
                {
                    "lap": number,
                    "time_ms": int(duration * i / 20),
                    "track_position": start + (end - start) * i / 20,
                    "speed": 130,
                    "gas": 90,
                    "brake": 0,
                }
                for i in range(21)
            ]

        samples = run(1, 300760) + run(1, 110347) + run(2, 52000, end=0.45)
        samples += run(3, 60000, start=0.4) + run(4, 0)
        analysis = LapAnalysis(samples)
        self.assertEqual(analysis.times, {1: 110347})
        comparison = analysis.comparison()
        self.assertIs(comparison.best, comparison.other)
        self.assertEqual(len(comparison.best.positions), 21)
        self.assertEqual(len(analysis.warm_samples(skip=0)), len(samples))

    def test_report_and_comparison_share_one_read_and_skip_incomplete_fuel_data(self):
        path = self.folder / "weekend_monza_20261221_123456.csv"
        lines = [";".join([*CSV_HEADER, "combustivel_l"])]
        for lap, end, duration, used in [(1, 1, 110000, 3), (2, 0.55, 61000, 1.5)]:
            for i in range(21):
                lines.append(
                    f"{lap};{i * end / 20};{duration * i / 20};123;3;5000;0;0;0;0;0;26;26;26;26;90;90;90;90;{20 - used * i / 20}"
                )
        path.write_text("\n".join(lines), encoding="utf-8")
        with (
            patch(
                "acc_coach.pit_report.read_latest_session", return_value=(read_race_samples(path), path)
            ) as read,
            patch("acc_coach.pit_report.ReferenceStore", return_value=ReferenceStore(self.root)),
        ):
            report = prepare_pit_report()
            self.assertIn("Melhor    : 1:50.000", report.text)
            self.assertIn("3.00 L/volta (1 volta)", report.text)
            self.assertEqual(report.comparison.best.number, 1)
            self.assertEqual(report.comparison.best.time_ms, 110000)
            self.assertEqual(report.track, "monza")
            read.assert_called_once_with(include_weekends=True)

    def test_segment_labels_cover_entire_track_and_ignore_clock_jumps(self):
        lap = [
            {"track_position": position, "time_ms": time_ms, "speed": 100, "gas": 90, "brake": 0}
            for position, time_ms in [(1, 10200), (0.9, 10000), (0.8, 1000)]
        ]
        last = analyze_segments(lap, segment_count=3)[-1]
        self.assertEqual((last["start_pct"], last["end_pct"]), (66, 100))
        self.assertEqual(last["time_ms"], 200)

    def test_report_without_data_has_no_chart(self):
        with patch("acc_coach.pit_report.read_latest_session", return_value=([], None)):
            report = prepare_pit_report()
            self.assertIsNone(report.comparison)
            self.assertIn("Nenhum arquivo CSV", report.text)

    def test_format_and_thresholds(self):
        self.assertEqual(format_lap_time(0), "--:--.---")
        self.assertEqual(format_lap_time(110080), "1:50.080")
        self.assertEqual(diagnose_tyre_pressure(25.9)[1], "SUBIR 6 cliques")
        self.assertIsNone(diagnose_tyre_pressure(27)[1])
