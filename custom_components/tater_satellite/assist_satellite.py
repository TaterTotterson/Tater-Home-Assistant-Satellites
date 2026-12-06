"""Assist satellite entity for Tater Native firmware."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncGenerator
from typing import Any

from homeassistant.components import assist_satellite, tts
from homeassistant.components.assist_pipeline import (
    PipelineEvent,
    PipelineEventType,
    PipelineStage,
)
from homeassistant.components.intent import (
    TimerEventType,
    TimerInfo,
    async_register_timer_handler,
)
from homeassistant.components.media_player import async_process_play_media_url
from homeassistant.core import callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .conversation_display import ConversationDisplayState
from .manager import SatelliteRuntime, TaterSatelliteManager
from .reply_playback import ExternalReply, LOCAL_REPLY, followup_marker
from .timers import timer_event_command
from .wake_audio import WakeCommandVadGuard, WakePrerollGate
from .wake_arbitration import WakeCandidate
from .wake_word_catalog import is_catalog_url

_LOGGER = logging.getLogger(__name__)
_PLAYBACK_COMMAND_SETTLE_SECONDS = 0.075
_ARBITRATION_BUFFER_BYTES = 256 * 1024
_CATALOG_WAKE_PREFIX = "catalog:"

_EVENT_NAMES = {
    PipelineEventType.RUN_START: "RUN_START",
    PipelineEventType.RUN_END: "RUN_END",
    PipelineEventType.WAKE_WORD_START: "WAKE_WORD_START",
    PipelineEventType.WAKE_WORD_END: "WAKE_WORD_END",
    PipelineEventType.STT_START: "STT_START",
    PipelineEventType.STT_VAD_START: "STT_VAD_START",
    PipelineEventType.STT_VAD_END: "STT_VAD_END",
    PipelineEventType.STT_END: "STT_END",
    PipelineEventType.INTENT_START: "INTENT_START",
    PipelineEventType.INTENT_PROGRESS: "INTENT_PROGRESS",
    PipelineEventType.INTENT_END: "INTENT_END",
    PipelineEventType.TTS_START: "TTS_START",
    PipelineEventType.TTS_END: "TTS_END",
    PipelineEventType.ERROR: "ERROR",
}

_STATE_BY_EVENT = {
    "STT_START": "listening",
    "STT_VAD_START": "listening",
    "STT_VAD_END": "thinking",
    "STT_END": "thinking",
    "INTENT_START": "thinking",
    "INTENT_PROGRESS": "thinking",
    "INTENT_END": "thinking",
    "TTS_START": "speaking",
    "TTS_END": "speaking",
}


async def async_setup_entry(
    hass,
    entry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up dynamically discovered Tater Assist satellites."""
    manager: TaterSatelliteManager = entry.runtime_data
    manager.register_platform(
        "assist_satellite",
        lambda runtime: [TaterAssistSatellite(runtime)],
        async_add_entities,
    )


class TaterAssistSatellite(assist_satellite.AssistSatelliteEntity):
    """A Tater Native satellite connected directly to Home Assistant."""

    entity_description = assist_satellite.AssistSatelliteEntityDescription(
        key="assist_satellite",
        name="Voice Assistant",
    )
    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_supported_features = (
        assist_satellite.AssistSatelliteEntityFeature.ANNOUNCE
        | assist_satellite.AssistSatelliteEntityFeature.START_CONVERSATION
    )

    def __init__(self, runtime: SatelliteRuntime) -> None:
        self.runtime = runtime
        self.manager = runtime.manager
        self.config_entry = runtime.manager.entry
        self._attr_unique_id = f"{runtime.device_id}_assist_satellite"
        self._attr_name = "Voice Assistant"
        self._bridge_task: asyncio.Task[None] | None = None
        self._wake_candidate: WakeCandidate | None = None
        self._accept_audio = False
        self._response_playback_pending = False
        self._external_reply: ExternalReply | None = None
        self._reply_playback_target = LOCAL_REPLY
        self._reply_intent: dict[str, Any] = {}
        self._arbitration_audio = bytearray()
        self._arbitration_buffer_full = False
        self._pipeline_event_lock = asyncio.Lock()
        self._conversation_display = ConversationDisplayState(runtime.device_id)
        self._wake_preroll_gate = WakePrerollGate()
        self._wake_command_vad_guard = WakeCommandVadGuard()
        runtime.assist_entity = self
        runtime.manager.attach_entity(runtime, self)

    @property
    def tts_options(self) -> dict[str, Any]:
        """Resolve this satellite's current preference for each HA TTS request."""
        preferred_format = self.runtime.effective_settings().get("tts_preferred_format", "wav")
        if preferred_format not in ("wav", "mp3"):
            preferred_format = "wav"
        return {
            tts.ATTR_PREFERRED_FORMAT: preferred_format,
            tts.ATTR_PREFERRED_SAMPLE_RATE: 16000,
            tts.ATTR_PREFERRED_SAMPLE_CHANNELS: 1,
            tts.ATTR_PREFERRED_SAMPLE_BYTES: 2,
        }

    @property
    def available(self) -> bool:
        """Return whether the satellite is online."""
        return self.runtime.connected

    @property
    def device_info(self):
        """Return device registry metadata."""
        from homeassistant.helpers.device_registry import DeviceInfo

        from .const import DOMAIN

        return DeviceInfo(
            identifiers={(DOMAIN, self.runtime.device_id)},
            name=self.runtime.name,
            manufacturer="Tater",
            model=self.runtime.board or "Native Satellite",
            sw_version=self.runtime.firmware_version or None,
            suggested_area=self.runtime.room or None,
        )

    @property
    def pipeline_entity_id(self) -> str | None:
        """Return the per-satellite Assist pipeline selector."""
        return self.runtime.pipeline_entity_id or None

    @property
    def vad_sensitivity_entity_id(self) -> str | None:
        """Return the per-satellite VAD selector."""
        return self.runtime.vad_entity_id or None

    @callback
    def async_get_configuration(
        self,
    ) -> assist_satellite.AssistSatelliteConfiguration:
        """Return available local wake words."""
        assets = self.manager.data.get("assets", {})
        available = [
            assist_satellite.AssistSatelliteWakeWord(
                id="hey_tater",
                wake_word="Hey Tater",
                trained_languages=["en"],
            )
        ]
        if isinstance(assets, dict):
            available.extend(
                assist_satellite.AssistSatelliteWakeWord(
                    id=asset_id,
                    wake_word=str(row.get("label") or "Custom wake word"),
                    trained_languages=["en"],
                )
                for asset_id, row in assets.items()
                if isinstance(row, dict) and row.get("kind") == "wake_model"
            )
        catalog_options = self.manager.wake_word_catalog.snapshot().get("options", [])
        if isinstance(catalog_options, list):
            available.extend(
                assist_satellite.AssistSatelliteWakeWord(
                    id=f"{_CATALOG_WAKE_PREFIX}{row.get('value')}",
                    wake_word=str(row.get("label") or "Catalog wake word"),
                    trained_languages=["en"],
                )
                for row in catalog_options
                if isinstance(row, dict) and row.get("value")
            )
        settings = self.runtime.effective_settings()
        active: list[str] = []
        if settings.get("wake_engine") == "micro_wake_word":
            asset_id = str(settings.get("wake_model_asset_id") or "")
            if settings.get("wake_word") == "custom_url" and asset_id:
                active = [asset_id]
            elif settings.get("wake_word") == "custom_url" and settings.get(
                "wake_word_url"
            ):
                wake_url = str(settings.get("wake_word_url") or "")
                if is_catalog_url(wake_url) and not asset_id:
                    wake_id = f"{_CATALOG_WAKE_PREFIX}{wake_url}"
                    if not any(row.id == wake_id for row in available):
                        available.append(
                            assist_satellite.AssistSatelliteWakeWord(
                                id=wake_id,
                                wake_word="Current catalog wake word",
                                trained_languages=["en"],
                            )
                        )
                    active = [wake_id]
                else:
                    available.append(
                        assist_satellite.AssistSatelliteWakeWord(
                            id="custom_url",
                            wake_word="External custom wake model",
                            trained_languages=["en"],
                        )
                    )
                    active = ["custom_url"]
            else:
                active = ["hey_tater"]
        return assist_satellite.AssistSatelliteConfiguration(
            available_wake_words=available,
            active_wake_words=active,
            max_active_wake_words=1,
        )

    async def async_set_configuration(
        self, config: assist_satellite.AssistSatelliteConfiguration
    ) -> None:
        """Set the active on-device wake model."""
        if not config.active_wake_words:
            await self.manager.async_set_device_settings(
                self.runtime.device_id, {"wake_engine": "off"}
            )
            return
        wake_id = config.active_wake_words[0]
        if wake_id == "hey_tater":
            values = {
                "wake_engine": "micro_wake_word",
                "wake_word": "hey_tater",
                "wake_model_asset_id": "",
                "wake_word_url": "",
            }
        elif wake_id == "custom_url":
            current = self.runtime.effective_settings()
            if not current.get("wake_word_url"):
                raise ValueError("External custom wake URL is missing")
            values = {
                "wake_engine": "micro_wake_word",
                "wake_detector_mode": "mww",
                "wake_word": "custom_url",
                "wake_model_asset_id": "",
            }
        elif wake_id.startswith(_CATALOG_WAKE_PREFIX):
            values = {
                "wake_engine": "micro_wake_word",
                "wake_detector_mode": "mww",
                "wake_word": "catalog",
                "wake_word_catalog_url": wake_id.removeprefix(
                    _CATALOG_WAKE_PREFIX
                ),
            }
        else:
            asset = self.manager.data.get("assets", {}).get(wake_id)
            if not isinstance(asset, dict) or asset.get("kind") != "wake_model":
                raise ValueError("Wake model is no longer available")
            values = {
                "wake_engine": "micro_wake_word",
                "wake_detector_mode": "mww",
                "wake_word": "custom_url",
                "wake_model_asset_id": wake_id,
            }
        await self.manager.async_set_device_settings(self.runtime.device_id, values)

    async def async_added_to_hass(self) -> None:
        """Register device timers when the entity is added."""
        await super().async_added_to_hass()
        if self.registry_entry is not None and self.registry_entry.device_id:
            self.async_on_remove(
                async_register_timer_handler(
                    self.hass,
                    self.registry_entry.device_id,
                    self._handle_timer_event,
                )
            )

    async def async_will_remove_from_hass(self) -> None:
        """Stop an active pipeline."""
        await self.async_device_voice_stop({"abort": True})
        if self.runtime.assist_entity is self:
            self.runtime.assist_entity = None
        await super().async_will_remove_from_hass()

    async def _audio_stream(self) -> AsyncGenerator[bytes]:
        # Selection can collect many small packets before STT starts. Keep that
        # prefix outside the ordinary bounded live queue, then feed it at normal
        # PCM chunk sizes so VAD sees the original stream in order.
        prefix = bytes(self._arbitration_audio)
        self._arbitration_audio.clear()
        for offset in range(0, len(prefix), 1024):
            yield prefix[offset : offset + 1024]
        while True:
            data = await self.runtime.audio_queue.get()
            if data is None:
                break
            yield data

    async def _run_pipeline(
        self,
        wake_word: str,
        conversation_id: str,
        audio_format: dict[str, Any],
        candidate: WakeCandidate,
        vad_guard: WakeCommandVadGuard,
    ) -> None:
        if conversation_id:
            self._conversation_id = conversation_id
        using_tater = (
            self.manager.tater_assistant.settings().get("assistant_mode") == "tater"
        )
        try:
            if not await candidate.decision:
                # A normal RUN_END quietly closes capture on Native, Echo and
                # Linux satellites; no error chime or STT/provider call needed.
                self._accept_audio = False
                self._wake_preroll_gate.finish(abort=True)
                self._arbitration_audio.clear()
                self.runtime.reset_audio()
                self.runtime.finish_audio()
                self.runtime.add_log(
                    "info",
                    "Another satellite is handling this wake.",
                    kind="wake.arbitration",
                )
                await self._async_forward_pipeline_event("RUN_END", {}, candidate)
                await self.runtime.async_send("state", {"state": "idle"})
                return
            if using_tater:
                await self.manager.tater_assistant.async_run_voice(
                    self.runtime,
                    self._audio_stream(),
                    audio_format,
                    conversation_id,
                    lambda event, data: self._async_forward_pipeline_event(
                        event, data, candidate
                    ),
                    vad_guard=vad_guard,
                )
            else:
                # HA Assist owns its own VAD. Preserve its original PCM stream;
                # trimming the margin here would also trim the STT input.
                await self.async_accept_pipeline_from_satellite(
                    audio_stream=self._audio_stream(),
                    start_stage=PipelineStage.STT,
                    end_stage=PipelineStage.TTS,
                    wake_word_phrase=wake_word or None,
                )
        except asyncio.CancelledError:
            self.manager.wake_arbitrator.cancel(candidate)
            raise
        except Exception as err:
            self._accept_audio = False
            self._arbitration_audio.clear()
            self.runtime.finish_audio()
            self.manager.wake_arbitrator.release(candidate)
            _LOGGER.exception("Voice pipeline failed for %s", self.runtime.device_id)
            await self.runtime.async_send(
                "voice.event",
                {
                    "event": "ERROR",
                    "data": {
                        "code": "pipeline_error",
                        "message": str(err) or type(err).__name__,
                    },
                },
            )
            await self.runtime.async_send("state", {"state": "error"})
            if using_tater:
                await self._async_forward_pipeline_event("RUN_END", {}, candidate)
        finally:
            if self._bridge_task is asyncio.current_task():
                self._bridge_task = None

    async def async_device_voice_start(self, payload: dict[str, Any]) -> bool:
        """Start an Assist run requested by firmware."""
        await self.async_device_voice_stop({"abort": True})
        self._reply_playback_target = self.manager.reply_playback.target_for(self.runtime)
        self._reply_intent = {}
        self.runtime.reset_audio()
        audio_format = (
            payload.get("audio_format")
            if isinstance(payload.get("audio_format"), dict)
            else {}
        )
        self._wake_preroll_gate.start(
            payload.get(
                "wake_preroll_boundary",
                audio_format.get("wake_preroll_boundary"),
            )
        )
        # Capture one guard per run: a normal stop may precede STT consuming
        # queued audio, and the next wake must not rearm the previous stream.
        self._wake_command_vad_guard = WakeCommandVadGuard(audio_format)
        wake_word = str(
            payload.get("wake_word") or payload.get("wake_word_phrase") or ""
        ).replace("_", " ")
        conversation_id = str(
            payload.get("conversation_id") or payload.get("conversation") or ""
        )
        self._accept_audio = True
        self._response_playback_pending = False
        self._arbitration_audio.clear()
        self._arbitration_buffer_full = False
        candidate = self.manager.wake_arbitrator.begin(
            self.runtime.device_id,
            self.runtime.name,
            self.runtime.room,
            wake_word,
            self.manager.wake_arbitration_settings(),
            audio_format,
        )
        self._wake_candidate = candidate
        self._bridge_task = self.config_entry.async_create_background_task(
            self.hass,
            self._run_pipeline(
                wake_word, conversation_id, audio_format, candidate,
                self._wake_command_vad_guard,
            ),
            f"tater_satellite_pipeline_{self.runtime.device_id}",
        )
        return True

    def device_audio(self, data: bytes) -> None:
        """Accept a PCM audio chunk from firmware."""
        if not self._accept_audio:
            return
        for chunk in self._wake_preroll_gate.add_audio(data):
            self._queue_command_audio(chunk)

    def _queue_command_audio(self, chunk: bytes) -> None:
        """Score without consuming audio, retaining a bounded selection prefix."""
        candidate = self._wake_candidate
        if candidate is not None:
            candidate.add_audio(chunk)
            if not candidate.decision.done() and not self._arbitration_buffer_full:
                if len(self._arbitration_audio) + len(chunk) <= _ARBITRATION_BUFFER_BYTES:
                    self._arbitration_audio.extend(chunk)
                    return
                # More than eight seconds of 16 kHz PCM in a <=3 second window
                # is an abnormal sender. Fall back to the bounded live queue.
                self._arbitration_buffer_full = True
        self.runtime.add_audio(chunk)

    def device_audio_boundary(self, payload: dict[str, Any]) -> bool:
        """Apply an ordered boundary between local wake and command audio."""
        accepted = self._wake_preroll_gate.mark_boundary(
            payload.get("kind"),
            payload.get("version"),
        )
        if accepted:
            self._wake_command_vad_guard.arm()
            _LOGGER.debug(
                "Wake pre-roll boundary received for %s",
                self.runtime.device_id,
            )
        return accepted

    async def async_device_voice_stop(self, payload: dict[str, Any]) -> None:
        """Stop or finalize a firmware-requested Assist run."""
        abort = bool(payload.get("abort"))
        fallback = self._wake_preroll_gate.finish(abort=abort)
        if fallback:
            _LOGGER.warning(
                "Wake pre-roll boundary missing for %s; forwarding %s buffered "
                "audio chunks to Assist",
                self.runtime.device_id,
                len(fallback),
            )
            for chunk in fallback:
                self._queue_command_audio(chunk)
        self.runtime.finish_audio()
        if abort:
            external = self._external_reply
            self._external_reply = None
            if external is not None and external.task is not None:
                external.task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await external.task
            self._accept_audio = False
            self._arbitration_audio.clear()
            with contextlib.suppress(Exception):
                await self._cancel_running_pipeline()
            if self._bridge_task is not None:
                self._bridge_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await self._bridge_task
                self._bridge_task = None
            if self._wake_candidate is not None:
                self.manager.wake_arbitrator.cancel(self._wake_candidate)
                self._wake_candidate = None
            self._response_playback_pending = False

    @callback
    def voice_playback_finished(self) -> None:
        """Keep the winning room claimed until actual firmware playback ends."""
        if self._response_playback_pending and self._wake_candidate is not None:
            self.manager.wake_arbitrator.release(self._wake_candidate)
        self._response_playback_pending = False

    @callback
    def on_pipeline_event(self, event: PipelineEvent) -> None:
        """Translate Home Assistant pipeline events to firmware commands."""
        event_name = _EVENT_NAMES.get(event.type)
        if not event_name:
            return
        source = event.data if isinstance(event.data, dict) else {}
        data: dict[str, Any] = {}
        if event.type is PipelineEventType.STT_END:
            output = source.get("stt_output")
            if isinstance(output, dict):
                data["text"] = str(output.get("text") or "")
        elif event.type is PipelineEventType.INTENT_PROGRESS:
            if source.get("tts_start_streaming"):
                data["tts_start_streaming"] = "1"
        elif event.type is PipelineEventType.INTENT_END:
            output = source.get("intent_output")
            if isinstance(output, dict):
                response = output.get("response")
                speech = (
                    response.get("speech")
                    if isinstance(response, dict)
                    and isinstance(response.get("speech"), dict)
                    else {}
                )
                plain = (
                    speech.get("plain") if isinstance(speech.get("plain"), dict) else {}
                )
                data = {
                    "conversation_id": str(output.get("conversation_id") or ""),
                    "continue_conversation": bool(output.get("continue_conversation")),
                    "speech": str(plain.get("speech") or ""),
                }
        elif event.type is PipelineEventType.TTS_START:
            data["text"] = str(source.get("tts_input") or "")
        elif event.type is PipelineEventType.TTS_END:
            output = source.get("tts_output")
            if isinstance(output, dict) and output.get("url"):
                data["url"] = async_process_play_media_url(
                    self.hass, str(output["url"])
                )
        elif event.type is PipelineEventType.ERROR:
            data = {
                "code": str(source.get("code") or "pipeline_error"),
                "message": str(source.get("message") or "Voice pipeline failed"),
            }

        self.hass.async_create_task(
            self._async_forward_pipeline_event(event_name, data, self._wake_candidate),
            f"tater_satellite_event_{event_name.lower()}",
        )

    async def _async_forward_pipeline_event(
        self,
        event_name: str,
        data: dict[str, Any],
        candidate: WakeCandidate | None = None,
    ) -> None:
        # Home Assistant delivers pipeline callbacks as independent tasks.
        # Keep each event's command group together, as Tater's single outbound
        # queue does, so RUN_END cannot race the firmware's playback-start log.
        async with self._pipeline_event_lock:
            if candidate is not self._wake_candidate:
                return
            external_target = self._reply_playback_target != LOCAL_REPLY
            if event_name == "RUN_END" and self._external_reply is not None:
                self._accept_audio = False
                self.runtime.finish_audio()
                self._external_reply.run_ended.set()
                return
            if event_name == "ERROR" and self._external_reply is not None:
                external = self._external_reply
                self._external_reply = None
                if external.task is not None:
                    external.task.cancel()
                self._response_playback_pending = False
            firmware_data = data
            if event_name == "INTENT_END" and external_target:
                self._reply_intent = dict(data)
                if self._external_reply is not None:
                    # Streaming HA TTS can start before the final intent result.
                    self._external_reply.intent = dict(data)
                # Only arm the device's follow-up after the external player ends.
                firmware_data = {**data, "continue_conversation": False}
            elif event_name == "TTS_END" and external_target:
                # Some firmware consumes the TTS URL directly from voice.event.
                firmware_data = {key: value for key, value in data.items() if key != "url"}
            await self.runtime.async_send(
                "voice.event", {"event": event_name, "data": firmware_data}
            )
            state = _STATE_BY_EVENT.get(event_name)
            if state:
                await self.runtime.async_send(
                    "state", {"state": state, "event": event_name}
                )
            display_payload = self._conversation_display.pipeline_event(
                event_name, data
            )
            if display_payload is not None and self.runtime.capabilities.get("screen"):
                await self.runtime.async_send(
                    "display.conversation", display_payload
                )
            if event_name == "STT_VAD_END":
                self._accept_audio = False
                self.runtime.finish_audio()
            if event_name == "TTS_END" and data.get("url"):
                self._response_playback_pending = True
                if external_target:
                    if self._external_reply is None:
                        external = ExternalReply(
                            candidate, self._reply_playback_target, str(data["url"]),
                            dict(self._reply_intent),
                        )
                        self._external_reply = external
                        external.task = self.config_entry.async_create_background_task(
                            self.hass, self._async_external_reply(external),
                            f"tater_external_reply_{self.runtime.device_id}",
                        )
                else:
                    sent = await self.runtime.async_send(
                        "play.url",
                        {"url": data["url"], "tts_kind": "response"},
                    )
                    if not sent:
                        self.voice_playback_finished()
                    # Let the firmware's playback-start callback release its
                    # client lock before the independently scheduled RUN_END.
                    await asyncio.sleep(_PLAYBACK_COMMAND_SETTLE_SECONDS)
            if event_name in {"RUN_END", "ERROR"}:
                self._accept_audio = False
                self.runtime.finish_audio()
                if not self._response_playback_pending and candidate is not None:
                    self.manager.wake_arbitrator.release(candidate)

    async def _async_external_reply(self, external: ExternalReply) -> None:
        error = ""
        try:
            await self.manager.reply_playback.async_play(
                self.runtime, external.target, external.url,
            )
        except asyncio.CancelledError:
            raise
        except Exception as err:
            error = str(err) or type(err).__name__
        # A very short reply or an early player error can finish before HA's
        # independent RUN_END callback. Finish the old run before reopening.
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(external.run_ended.wait(), timeout=1)
        await self._async_finish_external_reply(external, error)

    async def _async_finish_external_reply(self, external: ExternalReply, error: str) -> None:
        async with self._pipeline_event_lock:
            if self._external_reply is not external or external.candidate is not self._wake_candidate:
                return
            marker_queued = False
            if not error and self.runtime.connected:
                intent = external.intent
                if intent.get("continue_conversation") and intent.get("conversation_id"):
                    try:
                        clip_id = self.manager.tater_assistant.store_clip("audio/wav", followup_marker())
                        base = self.runtime.server_base_url or self.manager.public_base_url()
                        await self.runtime.async_send("voice.event", {"event": "INTENT_END", "data": intent})
                        marker_queued = await self.runtime.async_send("play.url", {
                            "url": f"{base}/api/tater/satellite/v1/tater/audio/{clip_id}",
                            "tts_kind": "response",
                        })
                        if marker_queued:
                            await asyncio.sleep(_PLAYBACK_COMMAND_SETTLE_SECONDS)
                        else:
                            error = "Could not resume listening on the satellite"
                    except asyncio.CancelledError:
                        raise
                    except Exception as err:
                        error = str(err) or type(err).__name__
            if error:
                self.runtime.last_error = f"Reply playback failed: {error}"
                self.runtime.add_log("error", self.runtime.last_error, kind="reply.playback")
                await self.runtime.async_send("voice.event", {
                    "event": "ERROR", "data": {"code": "reply_playback_failed", "message": self.runtime.last_error},
                })
            await self.runtime.async_send("voice.event", {"event": "RUN_END", "data": {}})
            display = self._conversation_display.pipeline_event("RUN_END", {})
            if display is not None and self.runtime.capabilities.get("screen"):
                await self.runtime.async_send("display.conversation", display)
            if not marker_queued:
                await self.runtime.async_send("state", {"state": "idle", "event": "RUN_END"})
                self.voice_playback_finished()
                with contextlib.suppress(Exception):
                    self.tts_response_finished()
            # A queued marker uses the existing firmware completion callback to
            # release arbitration and return HA to idle, without speaking locally.
            self._external_reply = None

    async def _play_announcement_parts(
        self,
        announcement: assist_satellite.AssistSatelliteAnnouncement,
        *,
        continue_after: bool,
    ) -> None:
        if announcement.preannounce_media_id:
            await self.runtime.async_play_url(
                announcement.preannounce_media_id,
                tts_kind="announcement",
            )
        if continue_after:
            conversation_id = self._conversation_id or ""
            await self.runtime.async_send(
                "voice.event",
                {
                    "event": "INTENT_END",
                    "data": {
                        "conversation_id": conversation_id,
                        "continue_conversation": True,
                    },
                },
            )
        await self.runtime.async_play_url(
            announcement.media_id,
            tts_kind="announcement",
        )

    async def async_announce(
        self, announcement: assist_satellite.AssistSatelliteAnnouncement
    ) -> None:
        """Play an Assist announcement on the satellite."""
        await self._play_announcement_parts(announcement, continue_after=False)

    async def async_start_conversation(
        self, start_announcement: assist_satellite.AssistSatelliteAnnouncement
    ) -> None:
        """Play a prompt and reopen the firmware microphone."""
        await self._play_announcement_parts(start_announcement, continue_after=True)

    @callback
    def _handle_timer_event(self, event_type: TimerEventType, timer: TimerInfo) -> None:
        """Forward built-in Home Assistant timer intents to the satellite."""
        message = timer_event_command(event_type, timer)
        if message is None:
            return
        command, payload = message
        self.hass.async_create_task(
            self.runtime.async_send(command, payload),
            f"tater_satellite_timer_{self.runtime.device_id}",
        )
