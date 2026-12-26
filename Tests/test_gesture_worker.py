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
        default = self.replay([])
        self.assertEqual(sum(e["type"] == "observation" for e in default), 1800)
        events = self.replay(["--no-observations"])
        self.assertEqual(events, [e for e in default if e["type"] != "observation"])
        self.assertEqual([e["type"] for e in events], ["ready", "trigger", "error"])
