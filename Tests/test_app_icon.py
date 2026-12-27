"""Exercise the real macOS converters in a disposable assets directory."""

import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(sys.platform == "darwin", "requires macOS icon tools")
class AppIconTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        assets = self.root / "assets"
        assets.mkdir()
        shutil.copyfile(ROOT / "assets/icon.png", assets / "icon.png")
        self.icon = assets / "AppIcon.icns"
        self.icon.write_bytes(b"previous")
        self.icon.chmod(0o600)

    def convert(self):
        result = subprocess.run(
            ["bash", ROOT / "update_app_icon.sh"], cwd=self.root, capture_output=True,
            env=dict(os.environ, PATH=f"{self.root}:{os.environ['PATH']}"),
        )
        self.assertFalse(list(self.icon.parent.glob(".handytab-icon.*")))
        return result

    def test_replacement_preserves_private_mode(self):
        self.convert().check_returncode()
        self.assertEqual(self.icon.read_bytes()[:4], b"icns")
        self.assertEqual(stat.S_IMODE(self.icon.stat().st_mode), 0o600)

    def test_partial_conversion_preserves_original(self):
        stub = self.root / "iconutil"
        stub.write_text('#!/bin/bash\nprintf partial > "${!#}"\nexit 42\n')
        stub.chmod(0o700)
        result = self.convert()
        self.assertEqual(result.returncode, 42)
        self.assertNotIn(b"Regenerated", result.stdout)
        self.assertEqual(self.icon.read_bytes(), b"previous")
        self.assertEqual(stat.S_IMODE(self.icon.stat().st_mode), 0o600)

    def test_directory_is_not_an_icon_destination(self):
        self.icon.unlink()
        self.icon.mkdir()
        result = self.convert()
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(b"Regenerated", result.stdout)
        self.assertEqual(list(self.icon.iterdir()), [])
