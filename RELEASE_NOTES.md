# Tater Satellite 1.4.48

## What's changed

- **Uploaded wake models.** Satellites now keep the download token when following the JSON link to the `.tflite` file. This fixes the “downloaded wake schema mismatch” error reported in [#32](https://github.com/TaterTotterson/Tater-Home-Assistant-Satellites/issues/32).
- **Existing uploads.** The bridge sends updated links for saved wake models and sounds when satellites reconnect. No re-upload or satellite firmware update is needed.

Update through Marketplace or HACS, restart Home Assistant, then refresh the bridge page.

[Full changelog](https://github.com/TaterTotterson/Tater-Home-Assistant-Satellites/compare/v1.4.47...v1.4.48)
