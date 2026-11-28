"""Publish a prepared release without replacing assets or resetting their counts."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import zipfile

from .build_release import PACKAGE_NAME, release_version


def gh(*arguments: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["gh", *arguments], text=True, capture_output=True, check=check)


def publish_release(repository: str, tag: str, directory: Path) -> None:
    version = release_version(tag)
    package = directory / PACKAGE_NAME
    checksum = hashlib.sha256(package.read_bytes()).hexdigest()
    if (directory / "sha256sums.txt").read_text() != f"{checksum}  {PACKAGE_NAME}\n":
        raise ValueError("Release checksum does not match the package.")
    with zipfile.ZipFile(package) as archive:
        if json.loads(archive.read("manifest.json")).get("version") != version:
            raise ValueError("The prepared package has the wrong version.")
        if archive.testzip():
            raise ValueError("The prepared package is corrupt.")
    notes = directory / "RELEASE_NOTES.md"
    if not notes.read_text().startswith(f"# Tater Satellite {version}\n"):
        raise ValueError("Release notes do not match the package version.")

    response = gh("api", f"repos/{repository}/releases/tags/{tag}", check=False)
    created = bool(response.returncode)
    if response.returncode:
        if "HTTP 404" not in response.stderr:
            raise RuntimeError(f"Could not read the release: {response.stderr.strip()}")
        gh("release", "create", tag, "--repo", repository, "--verify-tag", "--draft", "--title", f"Tater Satellite {version}", "--notes-file", str(notes))
        assets = {}
    else:
        assets = {asset["name"]: asset for asset in json.loads(response.stdout)["assets"]}

    uploads = []
    for name in (PACKAGE_NAME, "sha256sums.txt"):
        path = directory / name
        if name not in assets:
            uploads.append(str(path))
            continue
        expected = "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
        actual = assets[name].get("digest")
        if not actual:
            with tempfile.TemporaryDirectory(prefix="tater-release-asset-") as temp:
                downloaded = Path(temp) / name
                gh("release", "download", tag, "--repo", repository, "--pattern", name, "--output", str(downloaded))
                actual = "sha256:" + hashlib.sha256(downloaded.read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"Existing release asset {name} differs. Publish a new version; the download counter was preserved.")

    if uploads:
        gh("release", "upload", tag, *uploads, "--repo", repository)
    latest = ["--latest"] if created and "-" not in version else []
    gh("release", "edit", tag, "--repo", repository, "--title", f"Tater Satellite {version}", "--notes-file", str(notes), "--draft=false", f"--prerelease={str('-' in version).lower()}", *latest)
    print(f"Published {tag}; existing matching asset download counts were preserved.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--directory", required=True, type=Path)
    args = parser.parse_args()
    publish_release(args.repository, args.tag, args.directory)


if __name__ == "__main__":
    main()
