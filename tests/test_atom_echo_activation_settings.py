from __future__ import annotations

import ast
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components/tater_satellite"
spec = importlib.util.spec_from_file_location("atom_activation_settings", COMPONENT / "settings.py")
settings = importlib.util.module_from_spec(spec)
spec.loader.exec_module(settings)


class ActivationSettingsTests(unittest.TestCase):
    def test_schema_is_device_only_and_capability_gated(self):
        section = next(x for x in settings.SETTINGS_SCHEMA if x["section"] == "activation")
        self.assertEqual(section["scopes"], ["device"])
        self.assertEqual(section["required_capability"], "activation_mode_selection")
        (mode,) = section["fields"]
        self.assertEqual([x["value"] for x in mode["options"]], ["wake_word", "push_to_talk", "both"])
        self.assertIn("automatically", section["description"])
        self.assertNotIn("wake_boundary_enabled", settings.DEFAULT_SETTINGS)

    def test_payload_preserves_all_modes_and_never_sends_to_other_boards(self):
        for mode in ("wake_word", "push_to_talk", "both"):
            values = {"activation_mode": mode, "wake_boundary_enabled": False}
            payload = settings.firmware_payload(values, board="atom-echo")
            self.assertEqual(payload["activation_mode"], mode)
            self.assertNotIn("wake_boundary_enabled", payload)
            self.assertTrue(settings.DEVICE_ACTIVATION_KEYS.isdisjoint(settings.firmware_payload(values, board="voice-pe")))
        self.assertTrue(settings.DEVICE_ACTIVATION_KEYS.isdisjoint(settings.firmware_payload({}, board="atom-echo")))

    def test_invalid_mode_and_false_string(self):
        values = settings.normalize_settings({"activation_mode": "invalid", "wake_boundary_enabled": "false"})
        self.assertEqual(values["activation_mode"], "both")
        self.assertNotIn("wake_boundary_enabled", values)

    def test_first_bridge_push_does_not_overwrite_setup(self):
        tree = ast.parse((COMPONENT / "manager.py").read_text())
        cls = next(x for x in tree.body if isinstance(x, ast.ClassDef) and x.name == "TaterSatelliteManager")
        method = next(x for x in cls.body if isinstance(x, ast.FunctionDef) and x.name == "firmware_settings")
        namespace = {
            "Any": object, "text": lambda value: str(value or ""),
            "DEVICE_ACTIVATION_KEYS": settings.DEVICE_ACTIVATION_KEYS,
            "board_is_s3_screen": settings.board_is_s3_screen,
            "firmware_payload": settings.firmware_payload,
            "_local_utc_offset_seconds": lambda: 0,
        }
        exec(compile(ast.Module(body=[method], type_ignores=[]), "<firmware-settings>", "exec"), namespace)
        runtime = SimpleNamespace(board="atom-echo", capabilities={}, record={}, server_base_url="http://bridge.test")
        manager = SimpleNamespace(
            runtimes={"atom": runtime},
            data={},
            effective_settings=lambda _: settings.normalize_settings(runtime.record.get("overrides")),
            media=SimpleNamespace(output_channel_mode=lambda _: "mono"),
        )
        build = namespace[method.name]
        self.assertTrue(settings.DEVICE_ACTIVATION_KEYS.isdisjoint(build(manager, "atom")))
        runtime.record["overrides"] = {"activation_mode": "push_to_talk", "wake_boundary_enabled": False}
        payload = build(manager, "atom")
        self.assertEqual(payload["activation_mode"], "push_to_talk")
        self.assertNotIn("wake_boundary_enabled", payload)

        runtime.capabilities["wake_audio_streaming_version"] = 1
        runtime.record["overrides"]["wake_verifier_window_ms"] = 2000
        payload = build(manager, "atom")
        self.assertTrue(payload["wake_audio_streaming"])
        self.assertEqual(payload["wake_verifier_window_ms"], 1500)
        runtime.record["overrides"]["wake_verifier_window_ms"] = 500
        self.assertEqual(build(manager, "atom")["wake_verifier_window_ms"], 1500)
        runtime.board = "voice-pe"
        runtime.capabilities["wake_audio_streaming_version"] = 2
        payload = build(manager, "atom")
        self.assertTrue(payload["wake_audio_streaming"])
        self.assertEqual(payload["wake_audio_streaming_version"], 2)
        runtime.capabilities["wake_audio_streaming_version"] = 3
        ranged = build(manager, "atom")
        self.assertTrue(ranged["wake_audio_streaming"])
        self.assertEqual(ranged["wake_audio_streaming_version"], 3)
        self.assertEqual(ranged["wake_verifier_window_ms"], payload["wake_verifier_window_ms"])
        self.assertEqual(payload["wake_verifier_window_ms"], 500)

    def test_reported_setup_is_adopted_once_without_overwriting_explicit_edits(self):
        tree = ast.parse((COMPONENT / "manager.py").read_text())
        cls = next(x for x in tree.body if isinstance(x, ast.ClassDef) and x.name == "TaterSatelliteManager")
        method = next(x for x in cls.body if isinstance(x, ast.FunctionDef) and x.name == "_adopt_reported_device_activation")
        namespace = {
            "Any": object, "SatelliteRuntime": object,
            "supports_activation_controls": settings.supports_activation_controls,
            "DEVICE_ACTIVATION_KEYS": settings.DEVICE_ACTIVATION_KEYS,
            "normalize_settings": settings.normalize_settings,
        }
        exec(compile(ast.Module(body=[method], type_ignores=[]), "<activation-adoption>", "exec"), namespace)
        adopt = namespace[method.name]
        manager = SimpleNamespace(_settings_cache={"atom": {}}, store=mock.Mock(), data={})
        runtime = SimpleNamespace(board="atom-echo", capabilities={}, record={}, device_id="atom")
        self.assertTrue(adopt(manager, runtime, {"activation_mode": "wake_word", "wake_boundary_enabled": False}))
        self.assertEqual(runtime.record["overrides"], {"activation_mode": "wake_word"})
        runtime.record["overrides"]["activation_mode"] = "both"
        self.assertFalse(adopt(manager, runtime, {"activation_mode": "wake_word", "wake_boundary_enabled": True}))
        self.assertEqual(runtime.record["overrides"]["activation_mode"], "both")
        self.assertNotIn("atom", manager._settings_cache)
        manager.store.async_delay_save.assert_called_once()


if __name__ == "__main__":
    unittest.main()
