"""Reply destination persistence, player completion and satellite follow-up lifetimes."""
from __future__ import annotations

import asyncio
import copy
import importlib
import io
import logging
import shutil
from types import SimpleNamespace, ModuleType
import sys
import unittest
from unittest.mock import AsyncMock, Mock, patch
import wave

from test_tater_assistant import tater
from test_tts_format import settings, _manager as settings_manager
from test_wake_arbitration import load_methods

reply = importlib.import_module(f"{tater.__package__}.reply_playback")
WAV = tater.pcm_to_wav(b"\x20\0" * 1600, {"rate": 16000, "width": 2, "channels": 1})
SOURCE = "http://ha/api/tater/satellite/v1/tater/audio/source"


def player(entity_id="media_player.speaker", state="idle", **attributes):
    return SimpleNamespace(entity_id=entity_id, state=state, attributes={
        "friendly_name": "Living room speaker", "supported_features": reply.PLAY_MEDIA,
        **attributes,
    })


class PlayerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.states = {"media_player.speaker": player()}
        self.listeners = []
        self.unsubscribed = 0

        def listen(hass, ids, callback):
            self.assertEqual(ids, ["media_player.speaker"])
            self.assertTrue(getattr(callback, "_hass_callback", False))
            self.listeners.append(callback)

            def unsubscribe():
                self.listeners.remove(callback)
                self.unsubscribed += 1

            return unsubscribe

        self.events_module = SimpleNamespace(async_track_state_change_event=listen)
        def ha_callback(function):
            function._hass_callback = True
            return function

        self.module_patch = patch.dict(sys.modules, {
            "homeassistant.helpers.event": self.events_module,
            "homeassistant.core": SimpleNamespace(callback=ha_callback),
        })
        self.module_patch.start()
        self.addCleanup(self.module_patch.stop)
        self.service = AsyncMock()
        self.hass = SimpleNamespace(
            states=SimpleNamespace(get=self.states.get, async_all=lambda domain: list(self.states.values())),
            services=SimpleNamespace(async_call=self.service),
        )
        self.manager = SimpleNamespace(
            hass=self.hass, runtimes={},
            media=SimpleNamespace(target_from_entity_id=lambda entity_id: ""),
            tater_assistant=SimpleNamespace(
                clip=lambda clip_id: ("audio/wav", WAV) if clip_id == "source" else None,
                store_clip=Mock(return_value="ready-clip"),
            ),
            public_base_url=lambda: "http://ha",
        )
        self.router = reply.ReplyPlayback(self.manager)
        self.runtime = SimpleNamespace(device_id="sat", record={"overrides": {}}, effective_settings=lambda: {})
        self.manager.runtimes["sat"] = self.runtime

    def emit(self, state, media_id="http://ha/api/tater/satellite/v1/tater/audio/ready-clip"):
        old = self.states["media_player.speaker"]
        new = player(state=state, media_content_id=media_id)
        self.states[new.entity_id] = new
        for callback in list(self.listeners):
            callback(SimpleNamespace(data={"old_state": old, "new_state": new}))

    async def test_playback_waits_for_actual_finish_and_uses_a_complete_audio_url(self):
        started = asyncio.Event()

        async def start(domain, action, data, **kwargs):
            self.emit("playing", data["media_content_id"])
            started.set()

        self.service.side_effect = start
        job = asyncio.create_task(self.router.async_play(self.runtime, "media_player.speaker", SOURCE))
        await asyncio.wait_for(started.wait(), 1)
        self.assertFalse(job.done(), "an accepted play command is not playback completion")
        self.emit("idle")
        await asyncio.wait_for(job, 1)
        self.assertEqual(self.service.await_args.args[:2], ("media_player", "play_media"))
        data = self.service.await_args.args[2]
        self.assertEqual(data["media_content_type"], "audio/wav")
        self.assertTrue(data["media_content_id"].endswith("/ready-clip"))
        self.assertNotIn("announce", data)
        self.assertEqual(self.unsubscribed, 1)

    async def test_announcement_overlay_uses_duration_when_old_music_state_does_not_change(self):
        self.states["media_player.speaker"] = player(
            state="playing", media_content_id="http://music/song",
            supported_features=reply.PLAY_MEDIA | reply.ANNOUNCE,
        )

        async def old_music_ends(*args, **kwargs):
            self.emit("idle", "http://music/song")

        self.service.side_effect = old_music_ends
        start = asyncio.get_running_loop().time()
        with patch.object(reply, "END_MARGIN", 0.01):
            await self.router.async_play(self.runtime, "media_player.speaker", SOURCE)
        self.assertGreaterEqual(asyncio.get_running_loop().time() - start, 0.1)
        self.assertTrue(self.service.await_args.args[2]["announce"])
        self.assertFalse(self.listeners)

    async def test_buffering_timeout_cleans_up(self):
        self.service.side_effect = lambda *args, **kwargs: self.emit("buffering")
        with patch.object(reply, "START_TIMEOUT", 0.01):
            with self.assertRaisesRegex(RuntimeError, "did not start"):
                await self.router.async_play(self.runtime, "media_player.speaker", SOURCE)
        self.assertFalse(self.listeners)
        self.assertFalse(self.router._locks["media_player.speaker"].locked())

    async def test_unavailable_player_errors_without_sending_or_rerouting(self):
        self.states["media_player.speaker"] = player(state="unavailable")
        with self.assertRaisesRegex(RuntimeError, "unavailable"):
            await self.router.async_play(self.runtime, "media_player.speaker", SOURCE)
        self.service.assert_not_awaited()
        self.assertFalse(self.listeners)

    async def test_cancellation_removes_listener_and_releases_the_player_lock(self):
        started = asyncio.Event()
        self.service.side_effect = lambda *args, **kwargs: (self.emit("playing"), started.set())
        job = asyncio.create_task(self.router.async_play(self.runtime, "media_player.speaker", SOURCE))
        await asyncio.wait_for(started.wait(), 1)
        job.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await job
        self.assertFalse(self.listeners)
        self.assertFalse(self.router._locks["media_player.speaker"].locked())

    async def test_two_satellites_share_a_serialized_player(self):
        first_started = asyncio.Event()
        calls = []

        async def start(*args, **kwargs):
            calls.append(args)
            self.emit("playing")
            first_started.set()
            if len(calls) == 2:
                self.emit("idle")

        self.service.side_effect = start
        first = asyncio.create_task(self.router.async_play(self.runtime, "media_player.speaker", SOURCE))
        await asyncio.wait_for(first_started.wait(), 1)
        second = asyncio.create_task(self.router.async_play(self.runtime, "media_player.speaker", SOURCE))
        await asyncio.sleep(0)
        self.assertEqual(len(calls), 1)
        self.emit("idle")
        await asyncio.wait_for(asyncio.gather(first, second), 1)
        self.assertEqual(len(calls), 2)
        self.assertFalse(self.listeners)

    async def test_choices_preserve_offline_and_deleted_targets_and_ignore_non_players(self):
        self.states["media_player.speaker"] = player(state="unavailable")
        self.states["media_player.no_audio"] = player("media_player.no_audio", supported_features=0)
        self.runtime.record["overrides"]["reply_playback_target"] = "media_player.deleted"
        options = self.router.options()
        self.assertEqual(options[0], {"value": "device", "label": "This satellite"})
        values = {row["value"]: row["label"] for row in options}
        self.assertIn("(unavailable)", values["media_player.speaker"])
        self.assertIn("(unavailable)", values["media_player.deleted"])
        self.assertNotIn("media_player.no_audio", values)
        self.assertEqual(self.router.validate_target("media_player.speaker"), "media_player.speaker")
        for value in ("light.kitchen", "media_player.missing", "media_player.no_audio"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.router.validate_target(value)

    async def test_device_choice_is_persisted_and_reset_without_changing_other_satellites(self):
        manager = settings_manager()
        manager.reply_playback = self.router
        self.states["media_player.speaker"] = player(state="unavailable")
        await manager.async_set_device_settings("inherited", {"reply_playback_target": "media_player.speaker"})
        self.assertEqual(manager.effective_settings("inherited")["reply_playback_target"], "media_player.speaker")
        self.assertEqual(manager.effective_settings("wav")["reply_playback_target"], "device")
        await manager.async_set_device_settings("inherited", {"reply_playback_target": "device"})
        self.assertEqual(manager.effective_settings("inherited")["reply_playback_target"], "device")
        manager.async_save.reset_mock()
        with self.assertRaises(ValueError):
            await manager.async_set_device_settings("inherited", {"reply_playback_target": "light.kitchen"})
        manager.async_save.assert_not_awaited()

    async def test_manager_schema_populates_the_reply_player_options(self):
        cls = load_methods("manager.py", "TaterSatelliteManager", {"_settings_schema"},
            SETTINGS_SCHEMA=settings.SETTINGS_SCHEMA,
            _json_copy=lambda value, default: copy.deepcopy(value))
        manager = cls()
        manager.reply_playback = self.router
        manager.display_panels = SimpleNamespace(climate_field_options=lambda: [], room_temperature_field_options=lambda: [])
        fields = [field for section in manager._settings_schema() for field in section["fields"]]
        field = next(field for field in fields if field["key"] == "reply_playback_target")
        self.assertEqual(field["options"], self.router.options())

    async def test_selecting_the_originating_satellites_own_player_is_local(self):
        self.runtime.effective_settings = lambda: {"reply_playback_target": "media_player.speaker"}
        self.manager.media.target_from_entity_id = lambda entity_id: "sat"
        self.assertEqual(self.router.target_for(self.runtime), "device")

    async def test_remote_ha_tts_audio_is_fetched_with_a_bound(self):
        content = SimpleNamespace(read=AsyncMock(side_effect=[WAV, b""]))
        response = AsyncMock()
        response.__aenter__.return_value = SimpleNamespace(
            content=content, headers={"Content-Type": "audio/wav"}, raise_for_status=Mock(),
        )
        session = SimpleNamespace(get=Mock(return_value=response))
        with patch.dict(sys.modules, {"homeassistant.helpers.aiohttp_client": SimpleNamespace(async_get_clientsession=lambda hass: session)}):
            mime, data, duration = await self.router._audio("https://provider.test/speech.wav")
        self.assertEqual(mime, "audio/wav")
        self.assertAlmostEqual(duration, 0.1)
        self.assertEqual(data, WAV)

    async def test_ha_stream_is_reused_without_a_loopback_http_request(self):
        async def audio():
            yield WAV[:20]
            yield WAV[20:]

        stream = SimpleNamespace(content_type="audio/wav", async_stream_result=audio)
        getter = Mock(return_value=stream)
        with patch.dict(sys.modules, {"homeassistant.components.tts": SimpleNamespace(async_get_stream=getter)}):
            mime, data, duration = await self.router._audio("http://ha/api/tts_proxy/response")
        getter.assert_called_once_with(self.hass, "response")
        self.assertEqual((mime, data), ("audio/wav", WAV))
        self.assertAlmostEqual(duration, 0.1)

    async def test_oversized_ha_stream_is_closed(self):
        closed = asyncio.Event()

        async def audio():
            try:
                yield WAV
                yield WAV
            finally:
                closed.set()

        stream = SimpleNamespace(content_type="audio/wav", async_stream_result=audio)
        with patch.dict(sys.modules, {"homeassistant.components.tts": SimpleNamespace(async_get_stream=lambda hass, token: stream)}), patch.object(reply, "MAX_TTS_AUDIO_BYTES", 4):
            with self.assertRaisesRegex(RuntimeError, "too large"):
                await self.router._audio("http://ha/api/tts_proxy/response")
        self.assertTrue(closed.is_set())


class AudioTests(unittest.TestCase):
    def test_streaming_wav_gets_a_real_length_and_duration(self):
        streaming = bytearray(WAV)
        streaming[4:8] = b"\xff" * 4
        streaming[40:44] = b"\xff" * 4
        mime, result, duration = reply.prepare_audio("audio/wav", bytes(streaming))
        self.assertEqual(mime, "audio/wav")
        self.assertEqual(int.from_bytes(result[4:8], "little"), len(result) - 8)
        self.assertAlmostEqual(duration, 0.1)

    def test_followup_marker_is_silent_and_reply_target_is_host_only(self):
        with wave.open(io.BytesIO(reply.followup_marker())) as marker:
            self.assertEqual(marker.getnframes(), 2560)
            self.assertFalse(any(marker.readframes(2560)))
        for board in ("crown", "voice-pe", "satellite1", "s3-box", "thirdreality"):
            payload = settings.firmware_payload(settings.normalize_settings({
                "reply_playback_target": "media_player.speaker",
            }), board=board)
            self.assertNotIn("reply_playback_target", payload)
        self.assertNotIn("reply_playback_target", settings.VOICE_DEFAULT_SETTING_KEYS)

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg is not installed")
    def test_real_mp3_reply_has_a_duration_and_is_kept_in_its_original_format(self):
        audio_tools = importlib.import_module(f"{tater.__package__}.tts_audio")
        mp3 = asyncio.run(audio_tools.async_convert_tts_audio(shutil.which("ffmpeg"), WAV, "mp3"))
        mime, result, duration = reply.prepare_audio("audio/mpeg", mp3)
        self.assertEqual(mime, "audio/mpeg")
        self.assertEqual(result, mp3)
        self.assertGreater(duration, 0)
        self.assertLess(duration, 1)


class ReplyLifecycleTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.finish = asyncio.Event()
        self.started = asyncio.Event()
        self.jobs = []

        async def play(*args):
            self.started.set()
            await self.finish.wait()

        cls = load_methods("assist_satellite.py", "TaterAssistSatellite", {
            "_async_forward_pipeline_event", "_async_external_reply",
            "_async_finish_external_reply", "voice_playback_finished", "async_device_voice_stop",
            "_run_pipeline",
        }, LOCAL_REPLY="device", ExternalReply=reply.ExternalReply,
            followup_marker=reply.followup_marker, _PLAYBACK_COMMAND_SETTLE_SECONDS=0,
            _STATE_BY_EVENT={"INTENT_END": "thinking", "TTS_END": "speaking"},
            PipelineStage=SimpleNamespace(STT="stt", TTS="tts"), _LOGGER=logging.getLogger("reply-test"),
        )
        self.entity = cls()
        self.candidate = object()
        self.entity._wake_candidate = self.candidate
        self.entity._external_reply = None
        self.entity._reply_playback_target = "media_player.speaker"
        self.entity._reply_intent = {}
        self.entity._response_playback_pending = False
        self.entity._pipeline_event_lock = asyncio.Lock()
        self.entity._accept_audio = False
        self.entity._arbitration_audio = bytearray()
        self.entity._bridge_task = None
        self.entity._wake_preroll_gate = SimpleNamespace(finish=lambda **kwargs: [])
        self.entity._cancel_running_pipeline = AsyncMock()
        self.entity.tts_response_finished = Mock()
        self.entity._conversation_display = SimpleNamespace(pipeline_event=lambda event, data: {"event": event})
        self.entity.runtime = SimpleNamespace(
            device_id="sat", connected=True, capabilities={"screen": True},
            server_base_url="http://ha", async_send=AsyncMock(return_value=True),
            finish_audio=Mock(), add_log=Mock(),
        )
        self.entity.manager = SimpleNamespace(
            reply_playback=SimpleNamespace(async_play=AsyncMock(side_effect=play)),
            tater_assistant=SimpleNamespace(store_clip=Mock(return_value="marker")),
            wake_arbitrator=SimpleNamespace(release=Mock(), cancel=Mock()),
            public_base_url=lambda: "http://ha",
        )

        def spawn(hass, coroutine, name):
            task = asyncio.create_task(coroutine)
            self.jobs.append(task)
            return task

        self.entity.config_entry = SimpleNamespace(async_create_background_task=spawn)
        self.entity.hass = object()

    async def asyncTearDown(self):
        for job in self.jobs:
            job.cancel()
        await asyncio.gather(*self.jobs, return_exceptions=True)

    async def start(self, *, followup=False):
        await self.entity._async_forward_pipeline_event("INTENT_END", {
            "conversation_id": "conversation", "continue_conversation": followup, "speech": "The reply",
        }, self.candidate)
        await self.entity._async_forward_pipeline_event("TTS_END", {"url": SOURCE}, self.candidate)
        await self.entity._async_forward_pipeline_event("RUN_END", {}, self.candidate)
        await asyncio.wait_for(self.started.wait(), 1)

    def commands(self, kind):
        return [call.args[1] for call in self.entity.runtime.async_send.await_args_list if call.args[0] == kind]

    async def test_external_reply_holds_run_end_and_arbitration_until_finished(self):
        await self.start()
        self.assertFalse(self.commands("play.url"))
        self.assertNotIn("RUN_END", [event["event"] for event in self.commands("voice.event")])
        tts_event = next(event for event in self.commands("voice.event") if event["event"] == "TTS_END")
        self.assertNotIn("url", tts_event["data"])
        self.entity.manager.wake_arbitrator.release.assert_not_called()
        self.finish.set()
        await asyncio.wait_for(self.jobs[-1], 1)
        self.assertEqual(self.commands("voice.event")[-1]["event"], "RUN_END")
        self.entity.manager.wake_arbitrator.release.assert_called_once_with(self.candidate)
        self.entity.tts_response_finished.assert_called_once()
        self.assertFalse(self.entity._response_playback_pending)

    async def test_followup_only_arms_after_external_audio_then_uses_silent_marker(self):
        await self.start(followup=True)
        first = self.commands("voice.event")[0]
        self.assertFalse(first["data"]["continue_conversation"])
        self.finish.set()
        await asyncio.wait_for(self.jobs[-1], 1)
        intent = [event for event in self.commands("voice.event") if event["event"] == "INTENT_END"][-1]
        self.assertTrue(intent["data"]["continue_conversation"])
        self.assertEqual(self.commands("play.url"), [{
            "url": "http://ha/api/tater/satellite/v1/tater/audio/marker", "tts_kind": "response",
        }])
        mime, audio = self.entity.manager.tater_assistant.store_clip.call_args.args
        self.assertEqual(mime, "audio/wav")
        self.assertEqual(audio, reply.followup_marker())
        self.assertTrue(self.entity._response_playback_pending)
        self.entity.manager.wake_arbitrator.release.assert_not_called()
        self.entity.voice_playback_finished()
        self.entity.manager.wake_arbitrator.release.assert_called_once_with(self.candidate)

    async def test_failed_external_player_returns_idle_without_local_speech_or_followup(self):
        self.entity.manager.reply_playback.async_play.side_effect = RuntimeError("Player unavailable")
        self.started.set()
        await self.start(followup=True)
        await asyncio.wait_for(self.jobs[-1], 1)
        self.assertFalse(self.commands("play.url"))
        errors = [event for event in self.commands("voice.event") if event["event"] == "ERROR"]
        self.assertEqual(errors[0]["data"]["code"], "reply_playback_failed")
        self.assertIn("Player unavailable", self.entity.runtime.last_error)
        self.assertFalse(self.entity._response_playback_pending)
        self.entity.tts_response_finished.assert_called_once()

    async def test_streaming_tts_url_before_intent_end_keeps_the_late_followup_flag(self):
        await self.entity._async_forward_pipeline_event("TTS_END", {"url": SOURCE}, self.candidate)
        await asyncio.wait_for(self.started.wait(), 1)
        await self.entity._async_forward_pipeline_event("INTENT_END", {
            "conversation_id": "streamed-conversation", "continue_conversation": True,
            "speech": "Which room should I use?",
        }, self.candidate)
        await self.entity._async_forward_pipeline_event("RUN_END", {}, self.candidate)
        self.finish.set()
        await asyncio.wait_for(self.jobs[-1], 1)
        self.assertTrue(self.commands("play.url")[0]["url"].endswith("/marker"))
        intents = [event["data"] for event in self.commands("voice.event") if event["event"] == "INTENT_END"]
        self.assertFalse(intents[0]["continue_conversation"])
        self.assertTrue(intents[-1]["continue_conversation"])
        self.assertEqual(intents[-1]["conversation_id"], "streamed-conversation")

    async def test_abort_cancels_player_wait_and_prevents_late_followup(self):
        await self.start(followup=True)
        await self.entity.async_device_voice_stop({"abort": True})
        self.finish.set()
        await asyncio.sleep(0)
        self.assertTrue(self.jobs[-1].cancelled())
        self.assertFalse(self.commands("play.url"))
        self.assertIsNone(self.entity._external_reply)
        self.assertFalse(self.entity._response_playback_pending)

    async def test_superseded_completion_cannot_modify_a_new_turn(self):
        stale = reply.ExternalReply(object(), "media_player.speaker", SOURCE, {})
        await self.entity._async_finish_external_reply(stale, "")
        self.entity.runtime.async_send.assert_not_awaited()

    async def test_default_local_speaker_still_receives_the_original_reply(self):
        self.entity._reply_playback_target = "device"
        await self.entity._async_forward_pipeline_event("TTS_END", {"url": SOURCE}, self.candidate)
        self.assertEqual(self.commands("play.url"), [{"url": SOURCE, "tts_kind": "response"}])
        self.entity.manager.reply_playback.async_play.assert_not_awaited()

    async def test_both_assistant_owners_use_the_same_external_reply_path(self):
        async def audio():
            yield b"audio"

        async def events(callback):
            await callback("INTENT_END", {"speech": "Hello", "continue_conversation": False})
            await callback("TTS_END", {"url": SOURCE})
            await callback("RUN_END", {})

        self.entity._audio_stream = audio
        for mode in ("home_assistant", "tater"):
            with self.subTest(mode=mode):
                self.finish.clear()
                self.started.clear()
                self.entity.runtime.async_send.reset_mock()
                candidate = SimpleNamespace(decision=asyncio.get_running_loop().create_future())
                candidate.decision.set_result(True)
                self.entity._wake_candidate = candidate
                self.entity.manager.tater_assistant.settings = lambda: {"assistant_mode": mode}

                async def mini(satellite, stream, audio_format, conversation_id, callback, **kwargs):
                    await events(callback)

                async def ha(**kwargs):
                    await events(lambda event, data: self.entity._async_forward_pipeline_event(event, data, candidate))

                self.entity.manager.tater_assistant.async_run_voice = mini
                self.entity.async_accept_pipeline_from_satellite = ha
                await self.entity._run_pipeline("", "", {}, candidate, None)
                await asyncio.wait_for(self.started.wait(), 1)
                self.assertFalse(self.commands("play.url"))
                self.finish.set()
                await asyncio.wait_for(self.jobs[-1], 1)
                self.assertFalse(self.entity._response_playback_pending)


if __name__ == "__main__":
    unittest.main()
