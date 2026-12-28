"""Replay the worker protocol without loading MediaPipe or opening a camera."""

import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from handytab import gesture_worker


class ReplayDetector(gesture_worker.GestureDetector):
    def start(self):
        for _ in range(1800):
            self.on_observation("None", 0.0)
        self.on_gesture("Open_Palm", 0.95)
        self.on_error("disconnected")

    def stop(self):
        pass


class WorkerProtocolTests(unittest.TestCase):
    def replay(self, args):
        output = io.StringIO()
        with patch.object(gesture_worker, "GestureDetector", ReplayDetector), \
                patch("signal.signal"), redirect_stdout(output):
            self.assertEqual(gesture_worker.main(args), 0)
        return [json.loads(line) for line in output.getvalue().splitlines()]

    def test_app_skips_only_observations(self):
        ready = {"type": "ready", "target_gesture": "Open_Palm"}
        observation = {"type": "observation", "gesture": "None", "confidence": 0.0}
        trigger = {"type": "trigger", "gesture": "Open_Palm", "confidence": 0.95}
        error = {"type": "error", "message": "disconnected"}

        self.assertEqual(self.replay([]), [ready] + [observation] * 1800 + [trigger, error])
        self.assertEqual(self.replay(["--no-observations"]), [ready, trigger, error])
