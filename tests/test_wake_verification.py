"""Wake-check wait validation and transport headroom without a running HA."""

from __future__ import annotations

import ast
import asyncio
from collections.abc import AsyncGenerator
import hashlib
from pathlib import Path
import re
import time
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock

from test_handshake_and_wake_revision import settings

COMPONENT = Path(__file__).resolve().parents[1] / "custom_components/tater_satellite"


def verifier_scope():
    tree = ast.parse((COMPONENT / "wake_verifier.py").read_text())
    names = {
        "DEFAULT_MATCH_THRESHOLD",
        "DEFAULT_TIMEOUT_MS",
        "_TRANSPORT_ALLOWANCE_MS",
        "_PCM_CHUNK_BYTES",
        "WakeVerifierUnavailable",
        "normalize_phrase",
        "transcript_match_score",
        "async_verify_packet",
        "_failure_decision",
        "unavailable_result",
        "_async_transcribe",
        "_pcm_stream",
    }
    nodes = [
        node
        for node in tree.body
        if getattr(node, "name", "") in names
        or (
            isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id in names
                for target in node.targets
            )
        )
    ]
    import difflib

    scope = {
        "asyncio": asyncio,
        "hashlib": hashlib,
        "re": re,
        "time": time,
        "difflib": difflib,
        "Any": object,
        "AsyncGenerator": AsyncGenerator,
        "HomeAssistant": object,
        "text": lambda value: str(value or "").strip(),
        "parse_wake_verifier_packet": lambda data: {
            "request_id": 1,
            "pcm": b"audio",
            "enforce": True,
            "sample_count": 16000,
        },
    }
    exec(
        compile(ast.Module(body=nodes, type_ignores=[]), "<wake verifier>", "exec"),
        scope,
    )
    return scope


def settings_action(name="async_set_wake_verifier_settings", class_name="TaterSatelliteManager"):
    tree = ast.parse((COMPONENT / "manager.py").read_text())
    cls = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == class_name
    )
    method = next(
        node
        for node in cls.body
        if getattr(node, "name", "") == name
    )
    scope = {
        "Any": object,
        "STT_VERIFIER_MODES": settings.STT_VERIFIER_MODES,
        "text": lambda value: str(value or "").strip(),
        "WAKE_VERIFIER_SETTING_KEYS": {
            "wake_verifier_mode",
            "wake_verifier_threshold",
            "wake_verifier_window_ms",
            "wake_verifier_timeout_ms",
        },
    }
    exec(
        compile(
            ast.Module(body=[method], type_ignores=[]), "<verifier settings>", "exec"
        ),
        scope,
    )
    return scope[method.name]


class WakeVerificationTests(unittest.IsolatedAsyncioTestCase):
    def test_reset_clears_bridge_stt_results_without_changing_satellite_reports(self):
        clear = settings_action("clear_wake_verifier_statistics", "SatelliteRuntime")
        runtimes = {
            key: SimpleNamespace(
                last_status={"wake_engine": {"room_verifier": {"observed": 8}}},
                wake_verifier_count=3,
                wake_verifier_rejections=1,
                wake_verifier_fail_open=1,
                wake_verifier_last={"reason": "transcript_mismatch"},
                notify=Mock(),
            )
            for key in ("connected", "offline")
        }
        for runtime in runtimes.values():
            runtime.clear_wake_verifier_statistics = clear.__get__(runtime)

        reset = settings_action("reset_wake_verifier_statistics")
        reset(SimpleNamespace(runtimes=runtimes))

        for runtime in runtimes.values():
            self.assertEqual(runtime.wake_verifier_count, 0)
            self.assertEqual(runtime.wake_verifier_rejections, 0)
            self.assertEqual(runtime.wake_verifier_fail_open, 0)
            self.assertEqual(runtime.wake_verifier_last, {})
            self.assertEqual(runtime.last_status["wake_engine"]["room_verifier"]["observed"], 8)
            runtime.notify.assert_called_once()

    async def test_wait_save_validates_and_forwards_only_the_requested_settings(self):
        save = settings_action()
        group = AsyncMock(return_value={"saved": True})
        manager = SimpleNamespace(_async_set_global_setting_group=group)
        for timeout in (500, 1000, 1500, 2000):
            await save(
                manager,
                {"wake_verifier_mode": "enforce", "wake_verifier_timeout_ms": timeout},
            )
            self.assertEqual(
                group.call_args.args[0],
                {
                    "wake_verifier_mode": "enforce",
                    "wake_verifier_timeout_ms": timeout,
                },
            )
            self.assertIn(
                "wake_verifier_timeout_ms", group.call_args.kwargs["allowed_keys"]
            )
        group.reset_mock()
        for timeout in (
            None,
            True,
            -1,
            499,
            2001,
            "invalid",
            1000.5,
            float("nan"),
            float("inf"),
        ):
            with self.subTest(timeout=timeout), self.assertRaisesRegex(
                ValueError, "500 and 2000"
            ):
                await save(
                    manager,
                    {
                        "wake_verifier_mode": "enforce",
                        "wake_verifier_timeout_ms": timeout,
                    },
                )
        group.assert_not_awaited()
        await save(manager, {"wake_verifier_mode": "observe"})
        self.assertNotIn("wake_verifier_timeout_ms", group.call_args.args[0])

    async def test_audio_window_saves_independently_and_validates_before_saving(self):
        save = settings_action()
        group = AsyncMock(return_value={"saved": True})
        manager = SimpleNamespace(_async_set_global_setting_group=group)
        for window in (500, 1000, 1500, 2000):
            await save(
                manager,
                {
                    "wake_verifier_mode": "enforce",
                    "wake_verifier_window_ms": window,
                },
            )
            self.assertEqual(
                group.call_args.args[0],
                {
                    "wake_verifier_mode": "enforce",
                    "wake_verifier_window_ms": window,
                },
            )
            self.assertIn(
                "wake_verifier_window_ms", group.call_args.kwargs["allowed_keys"]
            )
            self.assertNotIn("wake_verifier_timeout_ms", group.call_args.args[0])
        group.reset_mock()
        for window in (
            None,
            True,
            -1,
            499,
            2001,
            "invalid",
            1000.5,
            float("nan"),
            float("inf"),
        ):
            with self.subTest(window=window), self.assertRaisesRegex(
                ValueError, "Verification audio window"
            ):
                await save(
                    manager,
                    {
                        "wake_verifier_mode": "enforce",
                        "wake_verifier_window_ms": window,
                    },
                )
        group.assert_not_awaited()
        await save(
            manager,
            {
                "wake_verifier_mode": "observe",
                "wake_verifier_window_ms": 2000,
                "wake_verifier_timeout_ms": 1000,
            },
        )
        self.assertEqual(
            group.call_args.args[0],
            {
                "wake_verifier_mode": "observe",
                "wake_verifier_window_ms": 2000,
                "wake_verifier_timeout_ms": 1000,
            },
        )

    async def test_verifier_modes_keep_device_overrides_independent(self):
        save = settings_action("async_set_wake_verifier_mode")
        device = SimpleNamespace(
            record={}, connected=True, capabilities={"room_verifier_toggle": True},
            notify=Mock(), public_snapshot=Mock(return_value={}),
        )
        manager = SimpleNamespace(
            runtimes={"kitchen": device}, async_save=AsyncMock(),
            async_push_settings=AsyncMock(return_value=True),
            _async_set_global_setting_group=AsyncMock(return_value={}),
        )
        await save(manager, "room", "off", device_id="kitchen")
        await save(manager, "stt", "observe", device_id="kitchen")
        self.assertEqual(device.record["overrides"], {
            "room_verifier_enabled": False, "wake_verifier_mode": "observe",
        })
        await save(manager, "room", "inherit", device_id="kitchen")
        self.assertEqual(device.record["overrides"], {"wake_verifier_mode": "observe"})
        await save(manager, "stt", "require_match", device_id="kitchen")
        self.assertEqual(device.record["overrides"], {"wake_verifier_mode": "require_match"})
        await save(manager, "stt", "inherit", device_id="kitchen")
        self.assertEqual(device.record["overrides"], {})
        await save(manager, "stt", "require_match")
        manager._async_set_global_setting_group.assert_awaited_once_with(
            {"wake_verifier_mode": "require_match"}, allowed_keys={"wake_verifier_mode"},
            label="Wake verifier", reset_override_keys={"wake_verifier_mode"},
        )
        manager._async_set_global_setting_group.reset_mock()
        await save(manager, "stt", "off")
        manager._async_set_global_setting_group.assert_awaited_once_with(
            {"wake_verifier_mode": "off"}, allowed_keys={"wake_verifier_mode"},
            label="Wake verifier", reset_override_keys={"wake_verifier_mode"},
        )
        device.capabilities.clear()
        with self.assertRaisesRegex(ValueError, "firmware"):
            await save(manager, "room", "on", device_id="kitchen")

    async def test_stt_tuning_can_be_saved_without_changing_mode(self):
        save = settings_action()
        group = AsyncMock(return_value={})
        manager = SimpleNamespace(_async_set_global_setting_group=group)
        await save(manager, {"wake_verifier_timeout_ms": 1000})
        self.assertEqual(group.call_args.args[0], {"wake_verifier_timeout_ms": 1000})

    def test_require_match_is_controller_policy_with_enforcing_firmware(self):
        for global_mode, override, expected in (
            ("require_match", {}, "require_match"),
            ("observe", {"wake_verifier_mode": "require_match"}, "require_match"),
            ("require_match", {"wake_verifier_mode": "off"}, "off"),
        ):
            merged = settings.merged_settings({"wake_verifier_mode": global_mode}, override)
            self.assertEqual(merged["wake_verifier_mode"], expected)
            for board in ("satellite1", "atom_echo", "crown"):
                self.assertEqual(
                    settings.firmware_payload(merged, board=board)["wake_verifier_mode"],
                    "enforce" if expected == "require_match" else expected,
                )

    async def test_empty_provider_result_only_blocks_when_match_required(self):
        scope = verifier_scope()
        # Exercise the real transcription adapter, including SUCCESS with no
        # text, rather than replacing it with an assumed unavailable result.
        scope["async_get_pipeline"] = Mock(
            return_value=SimpleNamespace(
                stt_engine="stt.parakeet",
                stt_language="en",
                language="en",
                id="pipeline",
                name="Test",
            )
        )
        scope["PipelineNotFound"] = type("PipelineNotFound", (Exception,), {})
        engine = SimpleNamespace(
            check_metadata=Mock(return_value=True),
            async_process_audio_stream=AsyncMock(
                return_value=SimpleNamespace(
                    result="success",
                    text="",
                )
            ),
        )
        scope["stt"] = SimpleNamespace(
            async_get_speech_to_text_engine=Mock(return_value=engine),
            SpeechMetadata=lambda **kwargs: SimpleNamespace(**kwargs),
            AudioFormats=SimpleNamespace(WAV="wav"),
            AudioCodecs=SimpleNamespace(PCM="pcm"),
            AudioBitRates=SimpleNamespace(BITRATE_16=16),
            AudioSampleRates=SimpleNamespace(SAMPLERATE_16000=16000),
            AudioChannels=SimpleNamespace(CHANNEL_MONO=1),
            SpeechResultState=SimpleNamespace(SUCCESS="success"),
        )
        for mode in ("observe", "enforce"):
            result = await scope["async_verify_packet"](
                None,
                b"packet",
                pipeline_id="pipeline",
                phrase="Hey Tater",
                mode=mode,
            )
            self.assertTrue(result["accepted"])
            self.assertFalse(result["available"])
            self.assertEqual(result["reason"], "stt_no_text_fail_open")

        for state, text, reason in (
            ("success", "  ", "stt_no_text_blocked"),
            ("error", "Hey Tater", "stt_provider_failed_blocked"),
            ("success", "weather", "transcript_mismatch"),
            ("success", "Hey Tater!", "matched"),
        ):
            engine.async_process_audio_stream.return_value = SimpleNamespace(result=state, text=text)
            result = await scope["async_verify_packet"](
                None, b"packet", pipeline_id="pipeline", phrase="Hey Tater", mode="require_match"
            )
            self.assertEqual(result["reason"], reason)
            self.assertEqual(result["accepted"], reason == "matched")
            self.assertTrue(result["available"])

    async def test_require_match_blocks_unscored_wakes_and_respects_threshold(self):
        scope = verifier_scope()
        for failure, phrase, reason in (
            (TimeoutError(), "Hey Juniper", "server_timeout_blocked"),
            (RuntimeError(), "Hey Juniper", "verifier_error_blocked: RuntimeError"),
            (scope["WakeVerifierUnavailable"]("pipeline_missing_fail_open"), "Hey Juniper", "pipeline_missing_blocked"),
            (None, "", "wake_phrase_unknown_blocked"),
        ):
            scope["_async_transcribe"] = AsyncMock(side_effect=failure)
            result = await scope["async_verify_packet"](
                None, b"packet", pipeline_id=None, phrase=phrase, mode="require_match"
            )
            self.assertEqual(result["reason"], reason)
            self.assertFalse(result["accepted"])
            self.assertTrue(result["available"])
        scope["_async_transcribe"] = AsyncMock(return_value=("hey jennifer", "id", "name", "stt"))
        for threshold, accepted in ((0.5, True), (0.95, False)):
            result = await scope["async_verify_packet"](
                None, b"packet", pipeline_id=None, phrase="Hey Juniper",
                mode="require_match", threshold=threshold,
            )
            self.assertEqual(result["accepted"], accepted)
            self.assertTrue(result["available"])

    async def test_require_match_rejection_is_sent_and_recorded(self):
        from test_wake_arbitration import load_methods

        scope = verifier_scope()
        scope["_async_transcribe"] = AsyncMock(side_effect=TimeoutError())
        manager = load_methods(
            "manager.py", "TaterSatelliteManager", {"_async_handle_wake_verifier_packet"},
            text=scope["text"], async_verify_packet=scope["async_verify_packet"],
            envelope=lambda kind, result: {"type": kind, "payload": result}, _LOGGER=Mock(),
        )()
        manager.hass = None
        manager.wake_verifier_phrase = lambda _: "Hey Juniper"
        ws = SimpleNamespace(closed=False, send_json=AsyncMock())
        runtime = SimpleNamespace(
            record={}, device_id="sat1", websocket=ws, send_lock=asyncio.Lock(),
            effective_settings=lambda: {"wake_verifier_mode": "require_match"},
            record_wake_verifier_result=Mock(),
        )
        await manager._async_handle_wake_verifier_packet(runtime, b"packet", ws)
        result = ws.send_json.await_args.args[0]["payload"]
        self.assertEqual((result["request_id"], result["accepted"], result["available"]), (1, False, True))
        runtime.record_wake_verifier_result.assert_called_once_with(result)

    async def test_longer_wait_reserves_transport_time_and_preserves_mismatch_rejection(
        self,
    ):
        scope = verifier_scope()
        scope["_async_transcribe"] = AsyncMock(
            return_value=("Hey tutor", "pipeline", "Tater", "stt.whisper")
        )
        real_wait_for = asyncio.wait_for
        wait = AsyncMock()

        async def checked_wait(awaitable, *, timeout):
            return await real_wait_for(awaitable, timeout=timeout)

        wait.side_effect = checked_wait
        scope["asyncio"] = SimpleNamespace(wait_for=wait)
        result = await scope["async_verify_packet"](
            None,
            b"packet",
            pipeline_id="pipeline",
            phrase="Hey Tater",
            mode="enforce",
            timeout_ms=1000,
        )
        self.assertEqual(wait.call_args.kwargs["timeout"], 0.75)
        self.assertEqual(result["timeout_ms"], 1000)
        self.assertEqual(result["stt_budget_ms"], 750)
        self.assertFalse(result["accepted"])
        self.assertTrue(result["available"])
        self.assertEqual(result["reason"], "transcript_mismatch")

    async def test_timeout_is_reported_as_unavailable_without_disabling_listening(self):
        scope = verifier_scope()
        scope["_async_transcribe"] = AsyncMock(side_effect=TimeoutError)
        result = await scope["async_verify_packet"](
            None,
            b"packet",
            pipeline_id="pipeline",
            phrase="Hey Tater",
            mode="enforce",
            timeout_ms=500,
        )
        self.assertEqual(result["stt_budget_ms"], 250)
        self.assertEqual(result["stt_ms"], 250)
        self.assertTrue(result["accepted"])
        self.assertFalse(result["available"])
        self.assertEqual(result["reason"], "server_timeout_fail_open")


if __name__ == "__main__":
    unittest.main()
