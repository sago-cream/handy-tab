import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

path = Path(__file__).with_name("release-control.py")
spec = importlib.util.spec_from_file_location("release_control", path)
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class ReleaseControlTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.dir = self.root / "assets"
        self.dir.mkdir()
        (self.dir / "app.zip").write_bytes(b"tested signed bytes")
        self.candidate = {"schemaVersion": 1, "version": "1.2.3", "changesThroughSha": "a" * 40}
        self.sha = "b" * 40
        self.run = {"head_sha": self.sha, "head_branch": "v1.2.3"}
        self.manifest = {"schemaVersion": 1, "tag": "v1.2.3", "sourceSha": self.sha, "runId": "123", "runAttempt": "1", "candidate": self.candidate, "files": release.inventory(self.dir, ["app.zip"])}
        (self.dir / "manifest.json").write_text(json.dumps(self.manifest))
        self.notes = self.root / "notes.md"
        self.notes.write_text("Customer-facing notes")
        self.output = self.root / "output"
        self.download = b"tested signed bytes"
        self.command = Mock(side_effect=self.fake_cmd)

    def fake_cmd(self, *args):
        if args[:2] == ("git", "rev-parse"):
            return self.sha
        if args[:2] == ("git", "ls-remote"):
            return self.sha + "\trefs/tags/v1.2.3"
        if args[:3] == ("git", "merge-base", "--is-ancestor"):
            return ""
        if args[:3] == ("gh", "release", "view"):
            return json.dumps({"isDraft": True, "isPrerelease": False, "assets": [{"name": "app.zip"}]})
        if args[:3] == ("gh", "release", "download"):
            (Path(args[-1]) / "app.zip").write_bytes(self.download)
            return ""
        if args[:3] == ("gh", "release", "edit"):
            self.assertIn("--title", args)
            self.assertEqual(args[args.index("--title") + 1], "v1.2.3")
            return ""
        self.fail(str(args))

    def publish(self):
        with patch.object(release, "candidate", return_value=self.candidate), patch.object(release, "verify_run", return_value=self.run), patch.object(release, "asset_names", return_value=["app.zip"]), patch.object(release, "NOTES", self.notes), patch.object(release, "cmd", self.command), patch.dict(os.environ, {"GITHUB_OUTPUT": str(self.output)}):
            release.publish("123", "1", self.dir)
            self.assertTrue(any(call.args[:3] == ("gh", "release", "edit") for call in self.command.call_args_list))

    def seal(self):
        target = self.root / "sealed"
        with patch.object(release, "candidate", return_value=self.candidate), \
                patch.object(release, "check_tag", return_value=self.sha), \
                patch.object(release, "asset_names", return_value=["app.zip"]), \
                patch.dict(os.environ, {"GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "1"}):
            release.seal("v1.2.3", self.dir, target)
        return target

    def test_seal_exact_assets(self):
        (self.dir / "manifest.json").unlink()
        target = self.seal()
        self.assertEqual(json.loads((target / "manifest.json").read_text()), self.manifest)
        self.assertEqual((target / "app.zip").read_bytes(), self.download)

    def test_seal_rejects_extra_before_copy(self):
        with self.assertRaisesRegex(SystemExit, "asset set differs"):
            self.seal()
        self.assertFalse((self.root / "sealed").exists())

    def test_seal_rejects_link_before_copy(self):
        (self.dir / "manifest.json").unlink()
        asset = self.dir / "app.zip"
        asset.symlink_to(asset.rename(self.root / "outside"))
        with self.assertRaisesRegex(SystemExit, "non-regular"):
            self.seal()
        self.assertFalse((self.root / "sealed").exists())

    def test_publish_rejects_linked_inputs(self):
        for name in ("manifest.json", "app.zip"):
            with self.subTest(name=name):
                item = self.dir / name
                original = item.rename(self.root / name)
                item.symlink_to(original)
                with self.assertRaisesRegex(SystemExit, "non-regular"):
                    self.publish()
                self.command.assert_not_called()
                item.unlink()
                original.rename(item)

    def test_publish_exact_bytes(self):
        self.publish()
        self.assertEqual(self.output.read_text(), "tag=v1.2.3\n")

    def test_changed_bytes_rejected(self):
        (self.dir / "app.zip").write_bytes(b"changed")
        with self.assertRaisesRegex(SystemExit, "checksum mismatch"):
            self.publish()

    def test_changed_draft_download_blocks_publication(self):
        self.download = b"replaced draft asset"
        with self.assertRaisesRegex(SystemExit, "Release asset bytes differ"):
            self.publish()
        self.assertFalse(any(call.args[:3] == ("gh", "release", "edit") for call in self.command.call_args_list))
        self.assertFalse(self.output.exists())

    def test_changed_candidate_rejected(self):
        self.candidate = {**self.candidate, "changesThroughSha": "c" * 40}
        with self.assertRaisesRegex(SystemExit, "provenance"):
            self.publish()

    def test_wrong_attempt_rejected(self):
        self.manifest["runAttempt"] = "2"
        (self.dir / "manifest.json").write_text(json.dumps(self.manifest))
        with self.assertRaisesRegex(SystemExit, "provenance"):
            self.publish()


class VersionTests(unittest.TestCase):
    def test_version_rejects_non_semver(self):
        for value in ["v1.2.3", "1.02.3", "1.2.3-beta"]:
            with self.assertRaises(SystemExit):
                release.version_tuple(value)


if __name__ == "__main__":
    unittest.main()
