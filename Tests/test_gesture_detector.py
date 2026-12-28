from types import SimpleNamespace
from unittest.mock import Mock, patch
import unittest

from handytab.gesture_detector import GestureDetector, GestureTriggerStateMachine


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

    def test_production_window(self):
        for misses, expected in [(2, True), (3, False)]:
            with self.subTest(misses=misses):
                state = GestureDetector("Open_Palm", self.fail)._state
                self.assertFalse(state.observe(True, True, 0))
                for i in range(misses):
                    self.assertFalse(state.observe(False, False, (i + 1) / 10))
                self.assertEqual(state.observe(True, True, (misses + 1) / 10), expected)

    def test_hold_and_interrupted_absence_do_not_rearm(self):
        state = GestureDetector("Open_Palm", self.fail)._state
        fired = [i for i in range(101) if state.observe(True, True, i / 10)]
        self.assertEqual(fired, [1])
        for t, present, ready in [
            (10.1, False, False), (10.4, True, False), (10.5, False, False),
            (10.8, True, True), (11.3, True, True), (11.4, True, True),
        ]:
            self.assertFalse(state.observe(present, ready, t))

    def test_production_deadlines(self):
        state = GestureDetector("Open_Palm", self.fail)._state
        self.assertFalse(state.observe(True, True, 0))
        self.assertTrue(state.observe(True, True, 0.1))
        self.assertFalse(state.observe(False, False, 4))
        self.assertFalse(state.observe(False, False, 4.349))
        self.assertEqual(state.phase, "triggered")
        self.assertFalse(state.observe(False, False, 4.35))
        self.assertEqual(state.phase, "cooldown")
        self.assertFalse(state.observe(True, True, 5.049))
        self.assertFalse(state.observe(True, True, 4.35 + 0.7))
        self.assertTrue(state.observe(True, True, 5.1))


class CameraReplayTests(unittest.TestCase):
    def replay(self, frames):
        events = []
        detector = GestureDetector(
            "Open_Palm",
            lambda *args: events.append(("trigger", *args)),
            lambda *args: events.append(("observation", *args)),
            self.fail,
        )
        detector._cv2 = Mock()
        detector._mp = Mock()
        detector._hand_quality_ok = Mock(return_value=True)
        recognizer = Mock()
        capture = detector._cv2.VideoCapture.return_value
        capture.get.return_value = 320
        clock = 0

        def read():
            nonlocal clock
            for clock, score in frames:
                if score == "read":
                    yield False, None
                    continue
                recognizer.recognize_for_video.side_effect = (
                    RuntimeError("lost frame") if score == "error" else None
                )
                gesture = SimpleNamespace(category_name="Open_Palm", score=score)
                recognizer.recognize_for_video.return_value = SimpleNamespace(
                    gestures=[[gesture]] if score else []
                )
                yield True, object()
            detector._stop_event.set()
            yield False, None

        capture.read.side_effect = read()
        with patch("handytab.gesture_detector.os.path.exists", return_value=True), \
                patch("handytab.gesture_detector.config.FRAME_SKIP", 1), \
                patch("handytab.gesture_detector.time") as timer, \
                patch.object(detector, "_create_recognizer", return_value=recognizer):
            timer.monotonic.side_effect = lambda: clock
            detector._run()
        capture.release.assert_called_once()
        recognizer.close.assert_called_once()
        return events

    def test_no_hand_and_threshold_callbacks(self):
        self.assertEqual(self.replay([(0, .45), (.1, 0), (.2, .44), (.3, .95)]), [
            ("observation", "Open_Palm", .45),
            ("observation", "No_Hand", 0.0),
            ("observation", "Open_Palm", .44),
            ("observation", "Open_Palm", .95),
            ("trigger", "Open_Palm", .95),
        ])

    def test_candidate_at_release_threshold_interrupts_absence(self):
        events = self.replay([(0, .9), (.1, .9), (.2, 0), (.4, .25), (.6, 0),
                              (.7, .9), (1.4, .9), (1.5, .9)])
        self.assertEqual([e for e in events if e[0] == "trigger"], [("trigger", "Open_Palm", .9)])

    def test_failures_age_hits_without_reporting_absence(self):
        for failure in ("read", "error"):
            with self.subTest(failure=failure):
                short = self.replay([(0, .9), (.1, failure), (.2, .9)])
                self.assertEqual(short[-1], ("trigger", "Open_Palm", .9))
                events = self.replay([(0, .9), (.1, failure), (.2, failure), (.3, failure),
                                      (1, .9), (1.1, .9), (1.2, 0), (1.4, failure),
                                      (1.6, 0), (1.7, .9), (3, .9), (3.1, .9)])
                hit = ("observation", "Open_Palm", .9)
                absent = ("observation", "No_Hand", 0.0)
                self.assertEqual(events, [hit, hit, hit, ("trigger", "Open_Palm", .9),
                                          absent, absent, hit, hit, hit])
