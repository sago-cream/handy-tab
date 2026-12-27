import unittest

from handytab.gesture_detector import GestureTriggerStateMachine


class GestureReplayTests(unittest.TestCase):
    def test_release_and_cooldown_require_fresh_hits(self):
        detector = GestureTriggerStateMachine(
            required_hits=2, window_size=4, release_absent_seconds=0.25, cooldown_seconds=0.5
        )
        # Even a hit just before rearming must not count toward the next gesture.
        frames = [
            (0, True, True),
            (0.125, True, True),
            (0.25, True, True),
            (0.375, False, False),
            (0.625, False, False),
            (1.0, True, True),
            (1.125, True, True),
            (1.25, True, True),
        ]
        fired = [t for t, present, ready in frames if detector.observe(present, ready, t)]
        self.assertEqual(fired, [0.125, 1.25])
