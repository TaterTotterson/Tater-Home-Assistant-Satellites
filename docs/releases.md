# Publishing bridge releases

1. Update `custom_components/tater_satellite/manifest.json` to the new version.
2. Move the completed changes from `Unreleased` into a matching `## X.Y.Z`
   section in `CHANGELOG.md`. This section becomes the release's **What's changed**.
   `RELEASE_NOTES.md` in the repository is a historical manual-release file;
   automation uses the versioned changelog.
3. Commit and push the changes, then push the matching `vX.Y.Z` tag.

The **Release bridge** workflow checks out that exact tag, checks its version
and notes, tests the release tooling, and runs HACS and Hassfest validation.
It then creates a GitHub Release with:

- `tater_satellite.zip`, containing the integration's files directly at the ZIP
  root, as required by the `zip_release` settings in `hacs.json`.
- `sha256sums.txt`, containing the package's SHA-256 checksum.
- Release notes from the matching changelog section and a full changelog link.

New stable releases become Latest. Tags such as `vX.Y.Z-rc.1` create
prereleases; their manifest and changelog versions must include `-rc.1` too.
New releases stay drafts until their assets are ready. Reruns do not change
which existing stable release is Latest.

To resume an interrupted release, rerun its workflow or run **Release bridge**
manually with that existing tag. Identical attached files are kept, preserving
their download counters. A different file under the same name stops publishing;
make a new version for changed packages.

Marketplace and HACS fetch the ZIP named in `hacs.json`. Its GitHub download
counter starts with these packaged releases and includes upgrades and repeat
downloads. Earlier source-archive downloads cannot be recovered into it.

Run the release-tool checks locally with:

```sh
python3 -m unittest discover -s tests -p 'test_release_*.py' -v
```
