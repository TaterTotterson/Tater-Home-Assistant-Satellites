# Tater Satellite 1.4.49

## What's changed

- **Require an STT match.** In **Wake Verifier → STT verification**, choose **Require match for all** or select **Require match** for one satellite. The bridge rejects wakes below your match threshold, empty transcripts, STT errors, and bridge timeouts. Existing settings stay unchanged.
- **Check the result.** The last check shows when the bridge rejected a wake because it got no transcript or timed out. The satellite's own report shows whether it received that decision in time.
- **No firmware update needed.** A satellite can still start listening if its own timer expires before the bridge replies. If that happens, increase **Wake-check wait** under **STT tuning**.

Update through Marketplace or HACS, restart Home Assistant, then refresh the bridge page.

[Full changelog](https://github.com/TaterTotterson/Tater-Home-Assistant-Satellites/compare/v1.4.48...v1.4.49)
