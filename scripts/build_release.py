"""Build the Marketplace package and release notes from a versioned changelog."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import zipfile


PACKAGE_NAME = "tater_satellite.zip"
REQUIRED_FILES = {
    "__init__.py", "config_flow.py", "manifest.json", "translations/en.json",
    "frontend/tater-satellite-panel.js",
}


def release_version(tag: str) -> str:
    if not re.fullmatch(r"v\d+\.\d+\.\d+(?:-[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*)?", tag):
        raise ValueError("Use a version tag such as v1.4.39 or v1.4.39-rc.1.")
    return tag[1:]


def changelog_section(changelog: str, version: str) -> str:
    headings = list(re.finditer(r"^##\s+(.+?)\s*$", changelog, re.MULTILINE))
    matches = [i for i, heading in enumerate(headings) if heading[1].strip("[]").removeprefix("v") == version]
    if len(matches) != 1:
        raise ValueError(f"CHANGELOG.md needs exactly one ## {version} section.")
    index = matches[0]
    end = headings[index + 1].start() if index + 1 < len(headings) else len(changelog)
    body = changelog[headings[index].end():end].strip()
    if not body:
        raise ValueError(f"CHANGELOG.md section {version} has no release notes.")
    return body


def build_release(root: Path, tag: str, output: Path, repository: str, previous_tag: str = "") -> None:
    version = release_version(tag)
    integration = root / "custom_components/tater_satellite"
    manifest = json.loads((integration / "manifest.json").read_text())
    if manifest.get("version") != version:
        raise ValueError(f"Tag {tag} does not match manifest version {manifest.get('version')}.")
    if manifest.get("domain") != "tater_satellite":
        raise ValueError("The package must contain the tater_satellite integration.")
    hacs = json.loads((root / "hacs.json").read_text())
    if hacs.get("zip_release") is not True or hacs.get("filename") != PACKAGE_NAME:
        raise ValueError(f"hacs.json must select the {PACKAGE_NAME} ZIP release.")
    changes = changelog_section((root / "CHANGELOG.md").read_text(), version)

    files: dict[str, Path] = {}
    for path in sorted(integration.rglob("*")):
        relative = path.relative_to(integration)
        if any(part.startswith(".") or part == "__pycache__" for part in relative.parts):
            continue
        if path.is_symlink():
            raise ValueError(f"Release packages cannot contain symlinks: {relative}")
        if path.is_file() and path.suffix not in {".pyc", ".pyo"}:
            files[relative.as_posix()] = path
    if missing := REQUIRED_FILES - files.keys():
        raise ValueError(f"Missing integration files: {', '.join(sorted(missing))}")

    output.mkdir(parents=True, exist_ok=True)
    package = output / PACKAGE_NAME
    with zipfile.ZipFile(package, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, path in files.items():
            entry = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, path.read_bytes(), compresslevel=9)
    with zipfile.ZipFile(package) as archive:
        if bad_file := archive.testzip():
            raise ValueError(f"Corrupt package entry: {bad_file}")

    checksum = hashlib.sha256(package.read_bytes()).hexdigest()
    (output / "sha256sums.txt").write_text(f"{checksum}  {PACKAGE_NAME}\n")
    base_url = f"https://github.com/{repository}"
    comparison = f"{base_url}/compare/{previous_tag}...{tag}" if previous_tag else f"{base_url}/releases/tag/{tag}"
    notes = (
        f"# Tater Satellite {version}\n\n## What's changed\n\n{changes}\n\n"
        "Update through Marketplace or HACS, restart Home Assistant, then refresh the bridge page.\n\n"
        f"[Full changelog]({comparison})\n"
    )
    (output / "RELEASE_NOTES.md").write_text(notes)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--repository", default="TaterTotterson/Tater-Home-Assistant-Satellites")
    args = parser.parse_args()
    release_version(args.tag)
    root = Path(__file__).resolve().parents[1]
    tag_commit = subprocess.check_output(["git", "rev-parse", "--verify", f"refs/tags/{args.tag}^{{commit}}"], cwd=root, text=True).strip()
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    if tag_commit != head:
        raise ValueError("Check out the release tag before building its package.")
    previous = subprocess.run(
        ["git", "describe", "--tags", "--match", "v[0-9]*", "--abbrev=0", f"{args.tag}^"],
        cwd=root, text=True, capture_output=True, check=False,
    )
    build_release(root, args.tag, args.output, args.repository, previous.stdout.strip() if previous.returncode == 0 else "")
    print(f"Prepared {args.tag}: {PACKAGE_NAME}, sha256sums.txt, RELEASE_NOTES.md")


if __name__ == "__main__":
    main()
