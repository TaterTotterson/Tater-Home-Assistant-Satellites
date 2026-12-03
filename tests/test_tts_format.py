"""Exercise TTS preferences through the bridge's save and entity paths."""
from __future__ import annotations

import ast
import asyncio
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock


COMPONENT = Path(__file__).resolve().parents[1] / "custom_components/tater_satellite"
SPEC = importlib.util.spec_from_file_location("tts_format_settings", COMPONENT / "settings.py")
settings = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(settings)


def _load_class(filename, class_name, methods, namespace):
    """Run the real methods without importing Home Assistant in host tests."""
    path = COMPONENT / filename
    source = ast.parse(path.read_text())
    original = next(node for node in source.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    constants = [
        node for node in source.body
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id in {
                "_GLOBAL_WAKE_VERIFIER_KEYS", "_WAKE_MODEL_SETTING_KEYS", "_WAKE_SOUND_SETTING_KEYS",
            } for target in node.targets
        )
    ]
    subject = ast.ClassDef(
        name="Subject", bases=[], keywords=[], decorator_list=[],
        body=[node for node in original.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in methods],
    )
    module = ast.Module(body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        *constants, subject,
    ], type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), str(path), "exec"), namespace)
    return namespace["Subject"]


Manager = _load_class("manager.py", "TaterSatelliteManager", {
    "async_set_global_settings", "_async_set_global_setting_group",
    "_global_override_keys", "async_set_device_settings",
}, {
    "asyncio": asyncio,
    "normalize_settings": settings.normalize_settings,
    "VOICE_DEFAULT_SETTING_KEYS": settings.VOICE_DEFAULT_SETTING_KEYS,
    "WAKE_FAMILY_SETTING_KEYS": settings.WAKE_FAMILY_SETTING_KEYS,
    "SHARED_WAKE_MODEL_SETTING_KEYS": settings.SHARED_WAKE_MODEL_SETTING_KEYS,
    "text": lambda value: str(value or "").strip(),
})
Entity = _load_class("assist_satellite.py", "TaterAssistSatellite", {"tts_options"}, {
    "tts": SimpleNamespace(
        ATTR_PREFERRED_FORMAT="preferred_format", ATTR_PREFERRED_SAMPLE_RATE="preferred_sample_rate",
        ATTR_PREFERRED_SAMPLE_CHANNELS="preferred_sample_channels", ATTR_PREFERRED_SAMPLE_BYTES="preferred_sample_bytes",
    ),
})


def _manager():
    manager = Manager()
    manager.data = {"global_settings": {}}
    manager.runtimes = {}
    manager.async_save = AsyncMock()
    manager.async_push_settings = AsyncMock(return_value=True)
    manager.effective_settings = lambda device_id: settings.merged_settings(
        manager.data["global_settings"], manager.runtimes[device_id].record["overrides"],
    )
    for device_id in ("inherited", "wav", "mp3"):
        runtime = SimpleNamespace(
            name=device_id, connected=True, notify=Mock(),
            record={"overrides": {} if device_id == "inherited" else {"tts_preferred_format_mode": device_id}},
        )
        runtime.effective_settings = lambda device_id=device_id: manager.effective_settings(device_id)
        runtime.public_snapshot = runtime.effective_settings
        manager.runtimes[device_id] = runtime
    return manager


class TtsFormatSettingsTests(unittest.TestCase):
    def test_old_configs_keep_wav_and_existing_audio_parameters(self):
        entity = Entity()
        entity.runtime = _manager().runtimes["inherited"]
        self.assertEqual(entity.tts_options, {
            "preferred_format": "wav", "preferred_sample_rate": 16000,
            "preferred_sample_channels": 1, "preferred_sample_bytes": 2,
        })
        self.assertEqual(entity.runtime.effective_settings()["tts_preferred_format_mode"], "inherit")

    def test_inheritance_matrix_ignores_stale_effective_values(self):
        for default in ("wav", "mp3"):
            for mode in ("inherit", "wav", "mp3"):
                with self.subTest(default=default, mode=mode):
                    values = settings.merged_settings({"tts_preferred_format": default}, {
                        "tts_preferred_format": "mp3" if default == "wav" else "wav",
                        "tts_preferred_format_mode": mode,
                    })
                    self.assertEqual(values["tts_preferred_format"], default if mode == "inherit" else mode)

    def test_normalization_rejects_unsupported_formats(self):
        for key, fallback in (("tts_preferred_format", "wav"), ("tts_preferred_format_mode", "inherit")):
            self.assertEqual(settings.normalize_settings({key: " MP3 "})[key], "mp3")
            self.assertEqual(settings.normalize_settings({key: "flac"})[key], fallback)
            base = settings.normalize_settings({key: "mp3"})
            self.assertEqual(settings.normalize_settings({key: "flac"}, base=base)[key], "mp3")

    def test_host_preferences_do_not_change_firmware_payloads(self):
        for board in ("crown", "atom-echo", "voice-pe", "s3-box", "respeaker-xvf3800", "satellite1", "thirdreality"):
            with self.subTest(board=board):
                before = settings.firmware_payload(settings.merged_settings({}, {}), board=board)
                after = settings.firmware_payload(settings.merged_settings({"tts_preferred_format": "mp3"}, {}), board=board)
                self.assertEqual(after, before)
                self.assertNotIn("tts_preferred_format", after)
                self.assertNotIn("tts_preferred_format_mode", after)

    def test_entity_options_are_fresh_and_invalid_format_falls_back_to_wav(self):
        entity = Entity()
        entity.runtime = SimpleNamespace(effective_settings=lambda: {"tts_preferred_format": "mp3"})
        first = entity.tts_options
        first["preferred_format"] = "flac"
        first["preferred_sample_rate"] = 48000
        self.assertEqual(entity.tts_options["preferred_format"], "mp3")
        self.assertEqual(entity.tts_options["preferred_sample_rate"], 16000)
        entity.runtime.effective_settings = lambda: {"tts_preferred_format": "flac"}
        self.assertEqual(entity.tts_options["preferred_format"], "wav")


class TtsFormatSaveTests(unittest.IsolatedAsyncioTestCase):
    async def test_global_changes_apply_live_and_preserve_explicit_device_choices(self):
        manager = _manager()
        entity = Entity()
        entity.runtime = manager.runtimes["inherited"]
        self.assertEqual(entity.tts_options["preferred_format"], "wav")
        for default in ("mp3", "wav"):
            saved = await manager.async_set_global_settings({"tts_preferred_format": default})
            self.assertEqual(saved["tts_preferred_format"], default)
            self.assertEqual(entity.tts_options["preferred_format"], default)
            for mode in ("wav", "mp3"):
                self.assertEqual(manager.effective_settings(mode)["tts_preferred_format"], mode)
                self.assertEqual(manager.runtimes[mode].record["overrides"]["tts_preferred_format_mode"], mode)
        self.assertEqual(manager.async_save.await_count, 2)

    async def test_device_override_and_return_to_global_apply_to_same_entity(self):
        manager = _manager()
        entity = Entity()
        entity.runtime = manager.runtimes["inherited"]
        await manager.async_set_device_settings("inherited", {"tts_preferred_format_mode": "mp3"})
        self.assertEqual(entity.tts_options["preferred_format"], "mp3")
        self.assertEqual(manager.data["global_settings"], {})
        self.assertEqual(manager.effective_settings("wav")["tts_preferred_format"], "wav")
        await manager.async_set_device_settings("inherited", {"tts_preferred_format_mode": "inherit"})
        self.assertEqual(entity.tts_options["preferred_format"], "wav")

    async def test_direct_device_api_format_is_an_explicit_override(self):
        manager = _manager()
        await manager.async_set_device_settings("inherited", {"tts_preferred_format": "MP3"})
        self.assertEqual(manager.runtimes["inherited"].record["overrides"], {
            "tts_preferred_format": "mp3", "tts_preferred_format_mode": "mp3",
        })
        await manager.async_set_global_settings({"tts_preferred_format": "mp3"})
        await manager.async_set_global_settings({"tts_preferred_format": "wav"})
        self.assertEqual(manager.effective_settings("inherited")["tts_preferred_format"], "mp3")
        # An explicit inherit choice takes precedence if an API client sends both keys.
        await manager.async_set_device_settings("inherited", {
            "tts_preferred_format": "mp3", "tts_preferred_format_mode": "inherit",
        })
        self.assertEqual(manager.effective_settings("inherited")["tts_preferred_format"], "wav")

    async def test_offline_override_is_saved_without_requiring_firmware_connection(self):
        manager = _manager()
        manager.runtimes["inherited"].connected = False
        saved = await manager.async_set_device_settings("inherited", {"tts_preferred_format_mode": "mp3"})
        self.assertEqual(saved["tts_preferred_format"], "mp3")
        manager.async_save.assert_awaited_once()
        manager.async_push_settings.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
