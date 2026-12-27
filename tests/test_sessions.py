import csv
import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from acc_coach.console_session import ConsoleSession
from acc_coach.race_broadcast import RaceStandings
from acc_coach.race_weekend import RaceWeekend
from acc_coach.reference_store import ReferenceStore
from acc_coach.shared_memory import GraphicsPage, PhysicsPage, StaticPage, TelemetryFrame
from acc_coach.telemetry_csv import CSV_HEADER, WEEKEND_HEADER, TelemetryRecorder


def frame(packet=0, *, track="monza", session=0, laps=0, pos=0.01, ms=0, last=0, pit=0, status=2):
    physics = PhysicsPage(packet_id=packet, speed_kmh=123.4, gear=4, fuel=20.25)
    physics.tyre_pressures[:] = (26.6, 26.7, 26.8, 26.9)
    physics.tyre_core_temperature[:] = (80, 81, 82, 83)
    physics.wheel_slip[:] = (0.1234, 0.2345, 0.3456, 0.4567)
    graphics = GraphicsPage(
        status=status,
        in_pit=pit,
        session=session,
        completed_laps=laps,
        track_position=pos,
        current_lap_ms=ms,
        last_lap_ms=last,
        position=2,
    )
    return TelemetryFrame(physics, graphics, StaticPage(track=track, car_model="GT3"))


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.reader(stream, delimiter=";"))


class SessionTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(redirect_stdout(io.StringIO()))
        self.recorder = TelemetryRecorder(root / "laps", weekend=True)
        self.addCleanup(self.recorder.close)
        self.store = ReferenceStore(root / "references")
        self.messages = []
        self.weekend = RaceWeekend(
            self.recorder,
            self.store,
            RaceStandings(),
            say=self.messages.append,
            log=Mock(),
            display=Mock(),
            clock=lambda: 100,
        )

    def test_weekend_keeps_lap_numbers_and_resets_packet_at_session_change(self):
        self.weekend.process(frame(status=1))
        self.weekend.process(frame(pit=1))
        self.weekend.process(frame())
        self.weekend.process(frame())
        self.weekend.process(frame(1, laps=1))
        first = self.recorder.path
        self.weekend.process(frame(1, session=1))
        self.weekend.process(frame(1, session=2))
        self.weekend.disconnect()
        data = rows(first)
        self.assertEqual(data[0], WEEKEND_HEADER)
        self.assertEqual([row[0] for row in data[1:]], ["1", "2", "3", "4"])
        self.assertEqual(data[1][-5:], ["20.25", "0.123", "0.235", "0.346", "0.457"])

    def test_restart_track_change_and_earlier_session_rotate_files(self):
        paths = []
        for item in (frame(session=2, laps=1), frame(session=2), frame(session=0), frame(track="spa")):
            self.weekend.process(item)
            paths.append(self.recorder.path)
        self.weekend.disconnect()
        self.assertEqual(len(set(paths)), 4)
        for path in paths:
            self.assertEqual(len(rows(path)), 2)

    def test_complete_lap_persists_reference_and_partial_lap_does_not_replace_it(self):
        for index in range(10):
            self.weekend.process(frame(index, pos=index / 10 + 0.01, ms=index * 11_000))
        self.weekend.process(frame(10, laps=1, last=110_000))
        self.weekend.process(frame(11, laps=2, last=109_000))
        best, segments = self.store.load("monza")
        self.assertEqual(best, 110_000)
        self.assertEqual(set(segments), set(range(10)))
        self.assertEqual(segments[9]["time_ms"], 11_000)
        self.assertEqual(segments[9]["average_speed"], 123.4)
        self.assertEqual(segments[1]["time_ms"], 11_000)
        self.assertEqual(self.store.history()["monza"][0]["best_lap_ms"], 109_000)
        self.assertIn("Nova referência salva! 1:50.000.", self.messages)
        self.weekend.disconnect()
        self.weekend.process(frame())
        self.assertEqual(self.weekend.best_ms, best)

    def test_failed_save_allows_another_slower_lap_to_be_saved(self):
        self.weekend.process(frame())
        segments = {i: {"time_ms": 11000} for i in range(10)}
        with patch.object(self.store, "save", side_effect=OSError("sem espaço")):
            self.weekend._complete_lap(frame(laps=1, last=110000).graphics, segments)
        self.assertEqual(self.weekend.best_ms, 0)
        self.weekend.log.assert_called_with("Não foi possível salvar a referência.")
        self.weekend._complete_lap(frame(laps=2, last=111000).graphics, segments)
        self.assertEqual(self.weekend.best_ms, 111000)
        self.assertEqual(self.store.load("monza"), (111000, segments))

    def test_transition_and_empty_phase_do_not_add_laps(self):
        self.weekend.process(frame(session=-1))
        self.assertIsNone(self.recorder.path)
        self.weekend.process(frame())
        path = self.recorder.path
        self.weekend.process(frame(1, session=-1))
        self.weekend.process(frame(2, session=1, pit=1))
        self.weekend.process(frame(3, session=2))
        self.weekend.disconnect()
        self.assertEqual([row[0] for row in rows(path)[1:]], ["1", "2"])
        self.assertEqual(self.weekend.car, "")
        self.assertEqual(self.weekend.best_ms, 0)

    def test_console_records_each_session_separately(self):
        recorder = TelemetryRecorder(self.recorder.folder)
        self.addCleanup(recorder.close)
        session = ConsoleSession(Mock(), recorder)
        session.process(frame())
        first = recorder.path
        session.process(frame(session=1))
        session.connection(False)
        self.assertNotEqual(recorder.path, first)
        self.assertTrue(first.name.startswith("session_monza_"))
        self.assertEqual(rows(first)[0], CSV_HEADER)
        self.assertEqual(len(rows(recorder.path)[1]), 19)

    def test_standalone_recorder_needs_no_static_map(self):
        recorder = TelemetryRecorder(self.recorder.folder)
        self.addCleanup(recorder.close)
        recorder.start()
        sample = frame()
        ConsoleSession(recorder=recorder).process(TelemetryFrame(sample.physics, sample.graphics))
        recorder.close()
        self.assertEqual(len(rows(recorder.path)), 2)

    def test_standalone_reconnect_accepts_same_packet_id(self):
        recorder = TelemetryRecorder(self.recorder.folder)
        self.addCleanup(recorder.close)
        recorder.start()
        session = ConsoleSession(recorder=recorder)
        session.process(frame(1))
        session.connection(False)
        session.connection(True)
        session.process(frame(1))
        self.assertEqual(recorder.count, 2)

    def test_voice_only_keeps_references_when_session_advances(self):
        voice = Mock()
        session = ConsoleSession(voice)
        session.process(frame())
        session.process(frame(1, pos=0.11, ms=5000))
        session.process(frame(2, session=1))
        self.assertEqual(session.coach.references[0]["time_ms"], 5000)
        self.assertFalse(self.recorder.folder.exists())

    def test_recording_after_reconnect_uses_new_file(self):
        self.weekend.process(frame())
        first = self.recorder.path
        self.weekend.disconnect()
        self.weekend.process(frame())
        self.weekend.disconnect()
        self.assertNotEqual(self.recorder.path, first)
        self.assertEqual(rows(first), rows(self.recorder.path))

    def test_empty_session_is_discarded(self):
        self.weekend.process(frame(pit=1))
        self.weekend.disconnect()
        self.assertFalse(self.recorder.path.exists())
