"""Exercise package layout, versioned notes, and counter-preserving publishing."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from scripts.build_release import PACKAGE_NAME, build_release, changelog_section, release_version
from scripts.publish_release import publish_release


REPOSITORY = "example/bridge"
TAG = "v1.2.3"


class ReleaseFixture(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "repo"
        self.integration = self.root / "custom_components/tater_satellite"
        self.output = Path(self.temporary.name) / "release"
        self.integration.mkdir(parents=True)
        (self.root / "hacs.json").write_text(json.dumps({"zip_release": True, "filename": PACKAGE_NAME}))
        (self.root / "CHANGELOG.md").write_text(
            "# Changelog\n\n## Unreleased\n\n- Future work.\n\n"
            "## 1.2.3\n\n- Fix the connection.\n\n## 1.2.2\n\n- Older work.\n"
        )
        (self.root / "README.md").write_text("Repository documentation")
        files = {
            "manifest.json": json.dumps({"domain": "tater_satellite", "version": "1.2.3"}),
            "__init__.py": "# Integration\n",
            "config_flow.py": "# Setup\n",
            "frontend/tater-satellite-panel.js": "// Panel\n",
            "frontend/dashboard-studio.js": "// Studio\n",
            "translations/en.json": "{}",
            "brand/icon.png": "image fixture",
            "__pycache__/module.pyc": "cached bytecode",
            "sub/module.pyo": "compiled bytecode",
            ".DS_Store": "Finder metadata",
            ".private/key": "private fixture",
        }
        for name, content in files.items():
            path = self.integration / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)

    def build(self):
        build_release(self.root, TAG, self.output, REPOSITORY, "v1.2.2")


class ReleasePackagingTests(ReleaseFixture):
    def test_package_extracts_directly_into_the_integration_directory(self):
        self.build()
        with zipfile.ZipFile(self.output / PACKAGE_NAME) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(set(archive.namelist()), {
                "manifest.json", "__init__.py", "config_flow.py",
                "frontend/tater-satellite-panel.js", "frontend/dashboard-studio.js",
                "translations/en.json", "brand/icon.png",
            })
            self.assertEqual(json.loads(archive.read("manifest.json"))["version"], "1.2.3")

    def test_package_is_reproducible_and_has_the_right_checksum(self):
        self.build()
        first = (self.output / PACKAGE_NAME).read_bytes()
        (self.integration / "config_flow.py").touch()
        self.build()
        self.assertEqual((self.output / PACKAGE_NAME).read_bytes(), first)
        self.assertEqual((self.output / "sha256sums.txt").read_text(), f"{hashlib.sha256(first).hexdigest()}  {PACKAGE_NAME}\n")

    def test_notes_only_include_the_released_changes(self):
        self.build()
        notes = (self.output / "RELEASE_NOTES.md").read_text()
        self.assertIn("## What's changed\n\n- Fix the connection.", notes)
        self.assertIn("/compare/v1.2.2...v1.2.3", notes)
        self.assertNotIn("Future work", notes)
        self.assertNotIn("Older work", notes)
        self.assertNotIn("No satellite firmware", notes)

    def test_stale_version_or_missing_changelog_cannot_build(self):
        with self.assertRaisesRegex(ValueError, "manifest version"):
            build_release(self.root, "v1.2.4", self.output, REPOSITORY)
        (self.root / "CHANGELOG.md").write_text("## Unreleased\n\n- Work in progress.\n")
        with self.assertRaisesRegex(ValueError, "exactly one"):
            self.build()
        self.assertFalse(self.output.exists())

    def test_empty_or_duplicate_release_sections_are_rejected(self):
        for text in ("## 1.2.3\n\n## 1.2.2\n- Old", "## 1.2.3\n- First\n## 1.2.3\n- Duplicate"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                changelog_section(text, "1.2.3")

    def test_wrong_hacs_layout_or_missing_runtime_files_are_rejected(self):
        (self.root / "hacs.json").write_text('{}')
        with self.assertRaisesRegex(ValueError, "ZIP release"):
            self.build()
        (self.root / "hacs.json").write_text(json.dumps({"zip_release": True, "filename": PACKAGE_NAME}))
        (self.integration / "config_flow.py").unlink()
        with self.assertRaisesRegex(ValueError, "Missing integration files"):
            self.build()

    def test_symlinks_cannot_pull_files_into_the_package(self):
        (self.integration / "outside.txt").symlink_to(self.root / "README.md")
        with self.assertRaisesRegex(ValueError, "symlinks"):
            self.build()

    def test_first_release_and_prerelease_versions(self):
        self.assertEqual(release_version("v1.2.3-rc.1"), "1.2.3-rc.1")
        for tag in ("main", "1.2.3", "v1.2", "v1.2.3/other"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                release_version(tag)
        build_release(self.root, TAG, self.output, REPOSITORY)
        self.assertIn("/releases/tag/v1.2.3", (self.output / "RELEASE_NOTES.md").read_text())


class ReleasePublishingTests(ReleaseFixture):
    def setUp(self):
        super().setUp()
        self.build()
        self.calls = []

    def fake_gh(self, assets=None, error="", fail_upload=False, legacy_contents=None):
        def run(*arguments, check=True):
            self.calls.append(arguments)
            if arguments[0] == "api":
                return subprocess.CompletedProcess(arguments, int(bool(error)), json.dumps({"assets": assets or []}), error)
            if arguments[:2] == ("release", "download"):
                name = arguments[arguments.index("--pattern") + 1]
                Path(arguments[arguments.index("--output") + 1]).write_bytes(legacy_contents[name])
            if arguments[:2] == ("release", "upload") and fail_upload:
                raise subprocess.CalledProcessError(1, arguments)
            return subprocess.CompletedProcess(arguments, 0, "", "")
        return patch("scripts.publish_release.gh", side_effect=run)

    def assets(self):
        return [{"name": name, "digest": "sha256:" + hashlib.sha256((self.output / name).read_bytes()).hexdigest()}
                for name in (PACKAGE_NAME, "sha256sums.txt")]

    def test_new_release_stays_draft_until_assets_are_uploaded(self):
        with self.fake_gh(error="Not Found (HTTP 404)"):
            publish_release(REPOSITORY, TAG, self.output)
        self.assertEqual([call[:2] for call in self.calls[1:]], [
            ("release", "create"), ("release", "upload"), ("release", "edit"),
        ])
        self.assertIn("--draft", self.calls[1])
        self.assertIn("--draft=false", self.calls[-1])
        self.assertIn("--prerelease=false", self.calls[-1])
        self.assertIn("--latest", self.calls[-1])
        self.assertFalse(any("--clobber" in call for call in self.calls))

    def test_rerun_keeps_identical_assets_and_their_counters(self):
        with self.fake_gh(assets=self.assets()):
            publish_release(REPOSITORY, TAG, self.output)
        self.assertEqual([call[:2] for call in self.calls[1:]], [("release", "edit")])
        self.assertNotIn("--latest", self.calls[-1])

    def test_prerelease_is_not_marked_latest(self):
        manifest = self.integration / "manifest.json"
        manifest.write_text(json.dumps({"domain": "tater_satellite", "version": "1.2.3-rc.1"}))
        (self.root / "CHANGELOG.md").write_text("## 1.2.3-rc.1\n\n- Test version.\n")
        build_release(self.root, "v1.2.3-rc.1", self.output, REPOSITORY)
        with self.fake_gh(error="Not Found (HTTP 404)"):
            publish_release(REPOSITORY, "v1.2.3-rc.1", self.output)
        self.assertIn("--prerelease=true", self.calls[-1])
        self.assertNotIn("--latest", self.calls[-1])

    def test_partial_upload_resumes_without_replacing_the_zip(self):
        with self.fake_gh(assets=self.assets()[:1]):
            publish_release(REPOSITORY, TAG, self.output)
        upload = next(call for call in self.calls if call[:2] == ("release", "upload"))
        self.assertIn(str(self.output / "sha256sums.txt"), upload)
        self.assertNotIn(str(self.output / PACKAGE_NAME), upload)

    def test_different_existing_asset_is_never_replaced(self):
        with self.fake_gh(assets=[{"name": PACKAGE_NAME, "digest": "sha256:different"}]):
            with self.assertRaisesRegex(ValueError, "download counter was preserved"):
                publish_release(REPOSITORY, TAG, self.output)
        self.assertEqual(len(self.calls), 1)

    def test_assets_without_github_digests_are_compared_by_downloading(self):
        contents = {name: (self.output / name).read_bytes() for name in (PACKAGE_NAME, "sha256sums.txt")}
        with self.fake_gh(assets=[{"name": name} for name in contents], legacy_contents=contents):
            publish_release(REPOSITORY, TAG, self.output)
        self.assertEqual(sum(call[:2] == ("release", "download") for call in self.calls), 2)
        self.assertFalse(any(call[:2] == ("release", "upload") for call in self.calls))

    def test_api_failure_does_not_try_to_create_a_duplicate_release(self):
        with self.fake_gh(error="Server error (HTTP 503)"):
            with self.assertRaisesRegex(RuntimeError, "Could not read"):
                publish_release(REPOSITORY, TAG, self.output)
        self.assertEqual(len(self.calls), 1)

    def test_failed_upload_never_publishes_the_draft(self):
        with self.fake_gh(error="Not Found (HTTP 404)", fail_upload=True):
            with self.assertRaises(subprocess.CalledProcessError):
                publish_release(REPOSITORY, TAG, self.output)
        self.assertFalse(any(call[:2] == ("release", "edit") for call in self.calls))

    def test_tampered_package_or_stale_notes_cannot_reach_github(self):
        (self.output / "sha256sums.txt").write_text("wrong")
        with self.fake_gh(), self.assertRaisesRegex(ValueError, "checksum"):
            publish_release(REPOSITORY, TAG, self.output)
        self.build()
        (self.output / "RELEASE_NOTES.md").write_text("# Tater Satellite 1.2.2\n")
        with self.fake_gh(), self.assertRaisesRegex(ValueError, "notes"):
            publish_release(REPOSITORY, TAG, self.output)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
