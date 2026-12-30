import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from acc_coach.reference_store import ReferenceStore


class ReferenceStoreTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def test_history_keeps_daily_best_per_car_and_last_thirty(self):
        store = ReferenceStore(self.root)
        for n in range(31):
            store.record_lap("Monza", f"Car {n}", 112000)
        store.record_lap("monza", "Car 30", 110000)
        store.record_lap("monza", "Car 30", 111000)
        store.record_lap("monza", "Car 31", 30000)
        entries = store.history()["monza"]
        self.assertEqual(len(entries), 30)
        self.assertEqual(entries[0]["car"], "Car 1")
        self.assertEqual(entries[-1]["best_lap_time"], "1:50.000")

    def test_incomplete_json_never_overwrites_previous_history(self):
        store = ReferenceStore(self.root)
        history = self.root / "lap_history.json"
        history.write_text('{"monza":', encoding="utf-8")
        self.assertEqual(store.history(), {})
        with self.assertRaises(ValueError):
            store.record_lap("monza", "GT3", 110000)
        self.assertEqual(history.read_text(encoding="utf-8"), '{"monza":')

    def test_malformed_history_is_safe_to_read_and_never_replaced(self):
        store = ReferenceStore(self.root)
        path = self.root / "historico.json"
        for content in [
            '{"monza":null}',
            '{"monza":[0]}',
            '{"monza":[{"data":"hoje","carro":"GT3","melhor_ms":"x"}]}',
        ]:
            with self.subTest(content=content):
                path.write_text(content, encoding="utf-8")
                self.assertEqual(store.history(), {})
                with self.assertRaises(ValueError):
                    store.record_lap("monza", "GT3", 110000)
                self.assertEqual(path.read_text(encoding="utf-8"), content)

    def test_corrupt_segment_cannot_crash_coaching(self):
        store = ReferenceStore(self.root)
        good = {"time_ms": 10000, "brake_position": None}
        store.save("monza", 112000, {1: good, 2: {"time_ms": 11000, "min_speed": "x"}})
        self.assertEqual(store.load("monza"), (112000, {1: good}))

    def test_failed_reference_write_preserves_last_good_lap(self):
        store = ReferenceStore(self.root)
        store.save("monza", 112000, {})
        with patch("acc_coach.reference_store.json.dump", side_effect=OSError("sem espaço")):
            with self.assertRaises(OSError):
                store.save("monza", 110000, {})
        self.assertEqual(store.load("monza"), (112000, {}))
        self.assertEqual(list(self.root.glob("tmp*")), [])

    def test_existing_history_remains_in_the_original_file(self):
        folder = self.root / "referencias"
        folder.mkdir()
        path = folder / "historico.json"
        entry = {"carro": "GT3", "data": "2025-10-01", "melhor_ms": 110000, "melhor_str": "1:50.000"}
        path.write_text(json.dumps({"monza": [entry]}), encoding="utf-8")
        with patch("acc_coach.app_paths.app_directory", return_value=self.root):
            store = ReferenceStore()
            self.assertEqual(store.history()["monza"][0]["best_lap_ms"], 110000)
            store.record_lap("spa", "GT3", 130000)
        saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(saved["monza"], [entry])
        self.assertEqual(saved["spa"][0]["melhor_ms"], 130000)
        self.assertFalse((folder / "lap_history.json").exists())
        self.assertFalse((self.root / "references").exists())

    def test_legacy_segment_fields_round_trip(self):
        store = ReferenceStore(self.root)
        path = self.root / "monza.json"
        stored = {"tempo_ms": 10100, "vel_min": 97, "ponto_freio": 0.1, "tc_pct": 12}
        path.write_text(json.dumps({"melhor_tempo_ms": 110000, "trechos": {"1": stored}}), encoding="utf-8")
        best, segments = store.load("monza")
        self.assertEqual(
            segments[1], {"time_ms": 10100, "min_speed": 97, "brake_position": 0.1, "tc_pct": 12}
        )
        store.save("monza", best, segments)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["trechos"]["1"], stored)
