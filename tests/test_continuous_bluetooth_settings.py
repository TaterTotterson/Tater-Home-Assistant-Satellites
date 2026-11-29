import importlib.util
from pathlib import Path
import unittest

PATH = Path(__file__).resolve().parents[1] / "custom_components/tater_satellite/settings.py"
SPEC = importlib.util.spec_from_file_location("continuous_settings", PATH)
settings = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(settings)


class ContinuousBluetoothSettingsTests(unittest.TestCase):
    def test_default_and_payload_are_capability_gated(self):
        values = settings.merged_settings({}, {})
        self.assertFalse(values["ble_continuous_scan"])
        self.assertNotIn("ble_continuous_scan", settings.firmware_payload(values))
        payload = settings.firmware_payload(values, capabilities={"ble_continuous_scan": True})
        self.assertFalse(payload["ble_continuous_scan"])
        self.assertNotIn("ble_continuous_scan_mode", payload)

    def test_inheritance_and_explicit_overrides_ignore_stale_effective_values(self):
        for enabled in (True, False):
            global_values = {"ble_continuous_scan": enabled}
            stale = {"ble_continuous_scan": not enabled, "ble_continuous_scan_mode": "inherit"}
            self.assertEqual(settings.merged_settings(global_values, stale)["ble_continuous_scan"], enabled)
            self.assertTrue(settings.merged_settings(global_values, {"ble_continuous_scan_mode": "on"})["ble_continuous_scan"])
            self.assertFalse(settings.merged_settings(global_values, {"ble_continuous_scan_mode": "off"})["ble_continuous_scan"])

    def test_schema_exposes_global_default_and_capability_gated_device_override(self):
        fields = {f["key"]: f for section in settings.SETTINGS_SCHEMA for f in section["fields"]}
        self.assertEqual(fields["ble_continuous_scan"]["scopes"], ["global"])
        self.assertEqual(fields["ble_continuous_scan_mode"]["required_capability"], "ble_continuous_scan")
        self.assertIn("ble_continuous_scan", settings.VOICE_DEFAULT_SETTING_KEYS)


if __name__ == "__main__":
    unittest.main()
