import ctypes
import mmap
import struct
import sys
import unittest
from contextlib import ExitStack
from threading import Event
from unittest.mock import MagicMock, Mock, patch
from uuid import uuid4

from acc_coach import shared_memory
from acc_coach.race_broadcast import CarUpdate, RaceStandings, parse_car_update, registration_packet
from acc_coach.speech import SpeechService, speak


class MemoryTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "O layout do ACC depende de wchar de 16 bits")
    def test_windows_layout(self):
        self.assertEqual(ctypes.sizeof(shared_memory.PhysicsPage), 256)
        self.assertEqual(ctypes.sizeof(shared_memory.GraphicsPage), 252)
        self.assertEqual(ctypes.sizeof(shared_memory.StaticPage), 200)
        self.assertEqual(shared_memory.GraphicsPage.track_position.offset, 248)
        self.assertEqual(shared_memory.PhysicsPage.tyre_pressures.offset, 88)

    @unittest.skipUnless(sys.platform == "win32", "Os mapas nomeados requerem Windows")
    def test_real_named_maps_use_independent_copies(self):
        name = "Local\\coach_test_" + uuid4().hex
        layouts = {
            "PHYSICS_MAP": shared_memory.PhysicsPage(packet_id=42),
            "GRAPHICS_MAP": shared_memory.GraphicsPage(status=2, completed_laps=3),
            "STATIC_MAP": shared_memory.StaticPage(track="monza"),
        }
        stop = Event()
        frames = []

        def receive(frame):
            frames.append(frame)
            stop.set()

        def connection(connected):
            if not connected:
                stop.set()

        with ExitStack() as stack:
            for key, value in layouts.items():
                tag = name + key
                stack.enter_context(patch.object(shared_memory, key, tag))
                handle = stack.enter_context(mmap.mmap(-1, ctypes.sizeof(value), tag))
                handle.write(bytes(value))
            shared_memory.poll_telemetry(stop, receive, connection)
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].physics.packet_id, 42)
        self.assertEqual(frames[0].graphics.completed_laps, 3)
        self.assertEqual(frames[0].static.track, "monza")
        self.assertFalse(shared_memory.shared_memory_exists(name + "PHYSICS_MAP"))

    @patch("acc_coach.shared_memory.shared_memory_exists", return_value=True)
    @patch("acc_coach.shared_memory.mmap.mmap")
    def test_partial_open_releases_first_map(self, open_map, exists):
        first = MagicMock()
        open_map.side_effect = [first, OSError()]
        with self.assertRaises(OSError), ExitStack() as stack:
            shared_memory._open_maps(stack, True)
        first.__exit__.assert_called_once()

    @patch("acc_coach.shared_memory.shared_memory_exists", return_value=False)
    @patch("acc_coach.shared_memory.mmap.mmap")
    def test_waiting_never_creates_acc_maps(self, open_map, exists):
        stop = Event()
        shared_memory.poll_telemetry(stop, self.fail, lambda connected: stop.set())
        open_map.assert_not_called()

    @patch("acc_coach.shared_memory._open_maps")
    def test_reconnect_after_invalid_read(self, open_maps):
        stop = Event()
        bad = [(shared_memory.PhysicsPage, b"")]
        good = [
            (layout, bytes(layout())) for layout in (shared_memory.PhysicsPage, shared_memory.GraphicsPage)
        ]
        open_maps.side_effect = [bad, good]
        statuses = []
        report_error = Mock()
        shared_memory.poll_telemetry(
            stop, lambda frame: stop.set(), statuses.append, retry=0, on_error=report_error
        )
        report_error.assert_called_once()
        self.assertEqual(statuses, [True, False, True])


class BroadcastTests(unittest.TestCase):
    def test_packet_layout_and_short_datagrams(self):
        self.assertEqual(
            registration_packet(), struct.pack("<BBH9sH3siH", 1, 4, 9, b"ACC_Coach", 3, b"asd", 250, 0)
        )
        data = bytearray(34)
        struct.pack_into("<BH", data, 0, 3, 123)
        struct.pack_into("<HH", data, 20, 200, 2)
        struct.pack_into("<fH", data, 28, 0.5, 3)
        self.assertEqual(parse_car_update(data), CarUpdate(123, 200, 2, 0.5, 3))
        self.assertIsNone(parse_car_update(data[:-1]))
        self.assertIsNone(parse_car_update(b""))

    def test_gaps_expire_and_positions_are_unique_after_overtake(self):
        clock = Mock(return_value=10)
        standings = RaceStandings(clock)
        standings.update(CarUpdate(1, 200, 1, 0.5, 1))
        standings.update(CarUpdate(2, 200, 2, 0.4, 1))
        standings.update(CarUpdate(2, 200, 1, 0.6, 1))
        self.assertEqual(standings.gaps(1, 100000), (None, None))
        standings.update(CarUpdate(1, 200, 2, 0.5, 1))
        self.assertAlmostEqual(standings.gaps(1, 100000)[1], 10)
        clock.return_value = 13
        standings.update(CarUpdate(2, 200, 1, 0.7, 1))
        self.assertEqual(standings.gaps(1, 100000), (None, None))

    def test_gaps_cross_finish_line(self):
        standings = RaceStandings()
        for pos, spline, laps in [(1, 0.01, 3), (2, 0.99, 2), (3, 0.98, 2)]:
            standings.update(CarUpdate(pos, 200, pos, spline, laps))
        front, back = standings.gaps(2, 100_000)
        self.assertAlmostEqual(front, 2)
        self.assertAlmostEqual(back, 1)
        standings.clear()
        self.assertEqual(standings.gaps(2, 100_000), (None, None))


class VoiceTests(unittest.TestCase):
    @patch("acc_coach.speech.subprocess.run")
    def test_text_is_passed_as_data(self, run):
        text = 'Pista "A" e $B'
        speak(text)
        self.assertNotIn(text, run.call_args.args[0][-1])
        self.assertEqual(run.call_args.kwargs["env"]["ACC_COACH_SPEECH"], text)

    def test_speaker_recovers_and_stops(self):
        speaker = Mock(side_effect=[OSError(), None])
        service = SpeechService(speaker=speaker, log=None)
        service.say("A")
        service.say("B")
        service.stop()
        service._thread.join(timeout=2)
        self.assertFalse(service._thread.is_alive())
        self.assertEqual(speaker.call_count, 2)
