import unittest

from acc_coach.driving_coach import DrivingCoach, SegmentStats, explain_segment_delta
from acc_coach.track_segments import segment_index, segment_names
from tests.test_sessions import frame


class DrivingCoachTests(unittest.TestCase):
    def test_segment_boundaries(self):
        self.assertEqual(segment_index(1.0), 9)
        self.assertEqual(segment_index(0.1), 1)
        self.assertEqual(segment_names("  MONZA_2020  ")[1], "Retifilo")
        self.assertEqual(segment_names("unknown")[9], "trecho 10")

    def test_gains_replace_reference_only_from_quarter_second(self):
        messages = []
        coach = DrivingCoach(messages.append)
        coach.start_track("monza")
        for duration in (5000, 4751, 4750, 5000):
            coach.reset_lap()
            coach.process(frame(), 0)
            coach.process(frame(pos=0.11, ms=duration), 0)
        self.assertEqual(coach.references[0]["time_ms"], 4750)
        self.assertEqual(
            messages,
            [
                "Ganhou 0.2 segundos em reta principal.",
                "Perdeu 0.2 segundos em reta principal.",
            ],
        )

    def test_summary_and_highest_priority_reason(self):
        stats = SegmentStats()
        physics = frame().physics
        physics.speed_kmh, physics.brake, physics.abs = 180, 0.7, 1
        stats.add(physics, 0.1)
        physics.speed_kmh, physics.brake, physics.abs = 90, 0, 0
        physics.gas, physics.tc = 0.9, 1
        stats.add(physics, 0.18)
        summary = stats.summary(6000)
        self.assertEqual(summary["average_speed"], 135.0)
        self.assertEqual(summary["max_brake"], 70.0)
        self.assertEqual(summary["average_throttle"], 45.0)
        self.assertEqual(summary["abs_pct"], 50.0)
        self.assertEqual(summary["tc_pct"], 50.0)
        self.assertEqual(summary["brake_position"], 0.1)
        self.assertEqual(summary["throttle_position"], 0.18)
        reference = dict(summary, min_speed=94, brake_position=0.11)
        self.assertEqual(explain_segment_delta(summary, reference), "freou mais cedo")

    def test_boundary_sample_belongs_to_new_segment_only(self):
        coach = DrivingCoach(self.fail, detailed=True)
        coach.process(frame(), 0)
        braking = frame(1, pos=0.11, ms=5000)
        braking.physics.brake = 0.75
        coach.process(braking, 1)
        coach.process(braking, 2, new_sample=False)
        self.assertEqual(coach.stats.count, 1)
        coach.process(frame(2, pos=0.21, ms=10000), 3)
        self.assertIsNone(coach.lap_segments[0]["brake_position"])
        self.assertEqual(coach.lap_segments[1]["brake_position"], 0.11)

    def test_invalid_lap_restart_and_skipped_segments_do_not_contaminate_next_lap(self):
        coach = DrivingCoach(self.fail, detailed=True)
        coach.process(frame(), 0)
        coach.process(frame(1, pos=0.11, ms=5000), 1)
        self.assertIn(0, coach.lap_segments)
        coach.process(frame(2, laps=1, last=0), 2)
        self.assertFalse(coach.lap_segments)
        coach.process(frame(3, laps=1, pos=0.31, ms=15000), 3)
        self.assertFalse(coach.lap_segments)
        coach.process(frame(4, laps=1, pos=0.41, ms=20000), 4)
        coach.process(frame(5, laps=0), 5)
        self.assertFalse(coach.lap_segments)

    def test_clock_resets_before_lap_counter_advances(self):
        coach = DrivingCoach(lambda _: None, detailed=True)
        finished = []
        coach.process(frame(pos=0.91, ms=99000), 0)
        coach.process(frame(1, pos=0, ms=10), 1)
        coach.process(
            frame(2, laps=1, ms=70, last=110000), 2, on_lap=lambda _, segments: finished.append(segments)
        )
        self.assertEqual(finished[0][9]["time_ms"], 11000)
        self.assertEqual(coach.segment, 0)
        self.assertEqual(coach.stats.count, 1)

    def test_pressure_thresholds_and_cooldown_are_mode_specific(self):
        sample = frame(laps=1)
        sample.physics.tyre_pressures[0] = 26.1
        basic, detailed = [], []
        DrivingCoach(basic.append).process(sample, 61)
        coach = DrivingCoach(detailed.append, detailed=True)
        for now in (61, 62, 121, 122):
            coach.process(sample, now)
        self.assertEqual(basic, [])
        self.assertEqual(detailed, ["Atenção, pneu abaixo da janela ideal."] * 2)

    def test_minimum_lap_time_depends_on_mode(self):
        for detailed in (True, False):
            messages = []
            coach = DrivingCoach(messages.append, detailed=detailed)
            coach.process(frame(), 0)
            coach.process(frame(laps=1, last=30_000), 1)
            self.assertEqual(messages, [] if detailed else ["Volta 1. 0 e 30.0."])
