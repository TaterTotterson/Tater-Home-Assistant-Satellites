"""Runtime manager for Tater Native satellites."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import hmac
import json
import logging
import secrets
import time
from collections import deque
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from aiohttp import ClientError, ClientTimeout, WSMsgType, web
from homeassistant.components.assist_pipeline import (
    async_get_pipeline,
    async_get_pipelines,
)
from homeassistant.components.assist_pipeline.error import PipelineNotFound
from homeassistant.components.http.ban import process_success_login, process_wrong_login
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.network import get_url
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify

from .const import (
    DOMAIN,
    API_BASE_PATH,
    MAX_AUDIO_QUEUE_CHUNKS,
    MAX_TEXT_MESSAGE_BYTES,
    PAIRING_CODE_TTL_SECONDS,
    PAIRING_MAX_FAILED_ATTEMPTS,
    STORAGE_KEY,
    STORAGE_VERSION,
)
from .awareness import AwarenessCoordinator
from .doorbell import DoorbellCoordinator
from .bluetooth_proxy import TaterBluetoothProxyManager
from .display_clock import (
    DISPLAY_CLOCK_INTERVAL_SECONDS,
    display_clock_payload,
    supports_display_clock,
)
from .display_panels import TaterDisplayPanelCoordinator
from .firmware import FirmwareCatalog, board_manifest_key, version_tuple
from .intercom import TaterIntercomCoordinator, is_intercom_request
from .identity import identity_text
from .media import TaterMediaCoordinator
from .reply_playback import ReplyPlayback
from .network import network_snapshot
from .ota import OTA_VERIFY_TIMEOUT_SECONDS, OtaState
from .pairing import (
    AuthFailureTracker,
    PAIRING_RETRY_GRACE_SECONDS,
    normalize_hardware_id,
    normalize_pairing_code,
    pairing_retry_token,
    rejected_credential_key,
)
from .protocol import (
    envelope,
    is_wake_verifier_packet,
    message_payload,
    message_type,
    parse_text_message,
    text,
)
from .sat_chat import MAX_SAT_CHAT_FRAME_BYTES, TaterSatChatCoordinator
from .tater_assistant import MiniTaterRuntime
from .dashboard_studio import DashboardStudio
from .settings import (
    DEFAULT_SETTINGS,
    DEVICE_ACTIVATION_KEYS,
    ECHO_SCREEN_DEFAULTS,
    EQUALIZER_SETTING_KEYS,
    SETTINGS_SCHEMA,
    SHARED_WAKE_MODEL_SETTING_KEYS,
    STT_VERIFIER_MODES,
    TRAINER_SETTING_KEYS,
    VOICE_DEFAULT_SETTING_KEYS,
    WAKE_FAMILIES,
    WAKE_FAMILY_SETTING_KEYS,
    WAKE_VERIFIER_SETTING_KEYS,
    board_is_echo_screen,
    board_is_s3_screen,
    firmware_payload,
    merged_settings,
    normalize_settings,
    normalize_wake_family_settings,
    reported_equalizer,
    speaker_defaults_for,
    supports_do_not_disturb,
    supports_activation_controls,
    supports_screen_text_style,
    wake_family_for,
)
from .trainer import TrainerLinkManager
from .wake_arbitration import (
    SETTINGS_FIELDS as WAKE_ARBITRATION_FIELDS,
    WakeArbitrator,
    normalize_settings as normalize_arbitration_settings,
)
from .wake_bundle import normalize_wake_json_url, parse_wake_bundle
from .wake_verifier import (
    async_verify_packet,
    normalize_phrase,
    unavailable_result,
)
from .wake_word_catalog import WakeWordCatalog, resolve_wake_word_source_values

if TYPE_CHECKING:
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

_LOGGER = logging.getLogger(__name__)
_MAX_MODEL_BYTES = 512 * 1024
_MAX_SOUND_BYTES = 512 * 1024
_MAX_DEVICE_TEXT_FRAME_BYTES = 1000
_IDENTIFY_SATELLITE_TEXT = (
    "Hey, over here. This is the satellite you're looking for. "
    "Yeah, over here. Can you hear me?"
)
_UNIFIED_WAKE_SETTINGS_MIGRATION_KEY = "unified_wake_settings_v1"
_GLOBAL_WAKE_VERIFIER_KEYS = {
    "wake_verifier_mode",
    "wake_verifier_phrase",
    "wake_verifier_phrase_url",
    "wake_verifier_threshold",
    "wake_verifier_window_ms",
    "wake_verifier_timeout_ms",
}
_WAKE_MODEL_SETTING_KEYS = set(WAKE_FAMILY_SETTING_KEYS)
_WAKE_SOUND_SETTING_KEYS = {
    "wake_sound_enabled",
    "wake_sound",
    "wake_sound_url",
    "wake_sound_asset_id",
}
_SETTINGS_WIRE_GROUPS = (
    ("activation_mode",),
    (
        "wake_engine",
        "wake_mww_enabled",
        "wake_oww_enabled",
        "wake_nww_enabled",
        "wake_word",
        "wake_word_url",
        "wake_model_revision",
        "wake_sensitivity",
        "wake_environment",
        "wake_threshold",
        "wake_sliding_window",
    ),
    (
        "oww_wake_word",
        "oww_wake_word_url",
        "oww_model_revision",
        "oww_threshold",
        "oww_patience",
        "nww_wake_word",
        "nww_wake_word_url",
        "nww_model_revision",
        "nww_architecture",
        "nww_threshold",
        "nww_patience",
    ),
    (
        "wake_audio_streaming",
        "wake_audio_streaming_version",
        "capture_wake_audio",
        "capture_close_misses",
        "close_miss_threshold",
        "trainer_app_url",
        "room_verifier_enabled",
        "wake_verifier_mode",
        "wake_verifier_window_ms",
        "wake_verifier_timeout_ms",
    ),
    (
        "wake_sound_enabled",
        "wake_sound",
        "wake_sound_url",
        "aec_enabled",
        "aec_strength_percent",
        "aec_delay_ms",
        "continued_chat",
        "barge_in_enabled",
        "volume_percent",
        "muted",
        "output_channel_mode",
        "audio_output_mode",
    ),
    (
        "led_brightness",
        "led_color",
        "led_listening_animation",
        "led_thinking_animation",
        "led_tool_call_animation",
        "led_replying_animation",
        "led_music_animation",
        "logging_level",
    ),
    (
        "screen_brightness",
        "screen_auto_brightness_enabled",
        "screen_auto_brightness_minimum",
        "screen_night_mode_enabled",
        "screen_night_brightness",
        "screen_night_start",
        "screen_night_end",
        "screen_night_display",
        "screen_clock_format",
        "screen_text_style",
        "screen_local_time_seconds",
    ),
)
EntityFactory = Callable[["SatelliteRuntime"], list[Any]]


def _token_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _safe_device_id(value: Any) -> str:
    token = "".join(
        ch for ch in text(value).lower() if ch.isalnum() or ch in {"-", "_"}
    )
    return token[:80]


def _json_copy(value: Any, default: Any) -> Any:
    try:
        return json.loads(json.dumps(value))
    except (TypeError, ValueError):
        return default


def _wake_profile_uses_custom_model(values: dict[str, Any]) -> bool:
    """Return whether a stored wake profile contains a selected custom model."""
    return bool(
        (
            text(values.get("wake_word")).lower() == "custom_url"
            and text(values.get("wake_word_url"))
        )
        or (
            text(values.get("oww_wake_word")).lower() == "custom_url"
            and text(values.get("oww_wake_word_url"))
        )
    )


def _compact_json(message: dict[str, Any]) -> str:
    """Serialize a device message without avoidable wire bytes."""
    return json.dumps(message, ensure_ascii=False, separators=(",", ":"))


def _settings_messages(
    settings: dict[str, Any],
    *,
    board: Any = "",
    capabilities: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Build settings frames for the receiving firmware family."""

    def _message(payload: dict[str, Any]) -> dict[str, Any]:
        return envelope("settings", payload, include_metadata=False)

    complete = _message(settings)
    # Echo firmware applies the wake detector pair as one coherent settings
    # snapshot. Tater uses this same atomic contract, and Echo's WebSocket
    # transport accepts the larger frame. Keep legacy fragmentation only for
    # the MWW/ESP family whose older receive windows are limited to 1,000 bytes.
    if wake_family_for(capabilities=capabilities, board=board) == "echo":
        return [complete]
    if len(_compact_json(complete).encode("utf-8")) <= _MAX_DEVICE_TEXT_FRAME_BYTES:
        return [complete]

    messages: list[dict[str, Any]] = []
    included: set[str] = set()
    for keys in _SETTINGS_WIRE_GROUPS:
        payload = {key: settings[key] for key in keys if key in settings}
        if payload:
            messages.append(_message(payload))
            included.update(payload)

    # Preserve forward compatibility if a newer integration adds a setting
    # before it is assigned to a logical wire group.
    remainder = {
        key: value for key, value in settings.items() if key not in included
    }
    if remainder:
        messages.append(_message(remainder))
    return messages


def _local_utc_offset_seconds() -> int:
    """Return Home Assistant's current local UTC offset in seconds."""
    offset = dt_util.now().utcoffset()
    return int(offset.total_seconds()) if offset is not None else 0


def _as_int(value: Any) -> int:
    """Return an integer without trusting device-provided status values."""
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def _room_verifier_snapshot(wake_engine: dict[str, Any], connected: bool) -> dict[str, Any] | None:
    """Read the satellite's on-device verifier counters independently of STT."""
    report = wake_engine.get("room_verifier")
    if not isinstance(report, dict) or not report:
        return None

    def count(key: str) -> int:
        value = report.get(key)
        return max(0, value) if type(value) is int else 0

    def measurement(key: str) -> float | int | None:
        value = report.get(key)
        return value if type(value) in (int, float) and float("-inf") < value < float("inf") else None

    mode = report.get("mode")
    mode = mode if mode in ("off", "observe", "enforce") else None
    observed = count("observed")
    rejected = min(observed, count("would_reject"))
    failures = count("failures")
    if mode == "off":
        last_score = threshold = last_ms = None
    else:
        last_score = measurement("last_score") if observed else None
        threshold = measurement("threshold")
        last_ms = measurement("last_ms") if observed else None
    last_result = None
    if last_score is not None and threshold is not None:
        rejected_last = last_score < threshold
        if mode == "enforce":
            last_result = "Rejected" if rejected_last else "Accepted"
        else:
            last_result = "Would reject" if rejected_last else "Would accept"

    if not connected:
        status = "Offline"
    elif report.get("enabled") is False:
        status = "Disabled"
    elif report.get("enabled") is True and report.get("last_error"):
        status = "Unavailable"
    elif report.get("profile_available") is False and not failures:
        status = "No verifier in wake model"
    elif mode == "off":
        status = "Off"
    elif report.get("ready") is True:
        status = {"observe": "Observe", "enforce": "Enforcing"}.get(mode, "Ready")
    else:
        status = "Unavailable" if failures else "Starting"

    return {
        "mode": mode,
        "status": status,
        "observed": observed,
        "would_accept": observed - rejected,
        "would_reject": rejected,
        "skipped": count("skipped"),
        "failures": failures,
        "arena_bytes": count("arena_bytes"),
        "last_result": last_result,
        "last_score": last_score,
        "threshold": threshold,
        "last_ms": last_ms if last_ms is not None and last_ms >= 0 else None,
    }


def _trainer_capture_snapshot(status: dict[str, Any]) -> dict[str, Any]:
    """Expose delivery diagnostics without forwarding arbitrary device status."""
    wake = status.get("wake_engine")
    capture = wake.get("capture") if isinstance(wake, dict) else None
    if not isinstance(capture, dict) or not capture:
        return {"reported": False}
    return {
        "reported": True,
        "upload_running": bool(capture.get("upload_running")),
        "upload_pending": bool(capture.get("upload_pending")),
        **{
            key: max(0, _as_int(capture.get(key)))
            for key in (
                "uploads",
                "upload_failures",
                "upload_deferred",
                "upload_skipped",
            )
        },
        "last_event_type": text(capture.get("last_event_type")),
        "last_error": text(capture.get("last_error")),
        "free_internal_heap": (
            max(0, _as_int(status["free_internal_heap"]))
            if "free_internal_heap" in status
            else None
        ),
    }


class SatelliteRuntime:
    """Live and persisted state for one satellite."""

    def __init__(
        self,
        manager: TaterSatelliteManager,
        device_id: str,
        record: dict[str, Any],
    ) -> None:
        self.manager = manager
        self.device_id = device_id
        self.record = record
        self.websocket: web.WebSocketResponse | None = None
        self.send_lock = asyncio.Lock()
        self.connected = False
        self.remote = ""
        self.server_base_url = ""
        self.last_seen = 0.0
        self.last_status: dict[str, Any] = {}
        self.last_error = ""
        self.logs: deque[dict[str, Any]] = deque(maxlen=250)
        self.audio_queue: asyncio.Queue[bytes | None] = asyncio.Queue(
            maxsize=MAX_AUDIO_QUEUE_CHUNKS
        )
        self.audio_drops = 0
        self.assist_entity: Any = None
        self.pipeline_entity_id = ""
        self.vad_entity_id = ""
        self.created_platforms: set[str] = set()
        self._entities: list[Any] = []
        self.playback_waiters: deque[asyncio.Future[bool]] = deque()
        self.pending_requests: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self.identity_lock = asyncio.Lock()
        self.media_session: dict[str, Any] = {}
        self.intercom_session: dict[str, Any] = {}
        self.ota = OtaState()
        self.connection_generation = 0
        self.clear_wake_verifier_statistics()
        self.wake_audio_assembler = None
        self.wake_capture_relay_running = False
        self.settings_sync_state = "never"
        self.settings_sync_message = "Settings have not been sent in this session."
        self.settings_last_push = 0.0
        self.settings_last_confirmed = 0.0
        self.settings_push_baseline = 0
        self.settings_push_count = 0
        self.settings_utc_offset: int | None = None

    @property
    def name(self) -> str:
        """Return the friendly device name."""
        return (
            text(self.record.get("name"))
            or text(self.record.get("device_name"))
            or self.device_id
        )

    @property
    def board(self) -> str:
        """Return the firmware board id."""
        return text(self.record.get("board"))

    @property
    def firmware_target(self) -> str:
        """Return the release target reported by the firmware."""
        return text(self.record.get("firmware_target"))

    @property
    def firmware_catalog_target(self) -> str:
        """Return the most specific identifier used for release selection."""
        return self.firmware_target or self.board

    @property
    def firmware_version(self) -> str:
        """Return the installed firmware version."""
        return text(self.record.get("firmware_version"))

    @property
    def room(self) -> str:
        """Return the room last confirmed by the satellite."""
        return text(self.record.get("room"))

    @property
    def ota_in_progress(self) -> bool:
        """Return whether an OTA attempt is awaiting verified completion."""
        return self.ota.in_progress

    @property
    def ota_progress(self) -> int | None:
        """Return OTA progress, reserving 100% for reboot verification."""
        return self.ota.progress

    @property
    def ota_message(self) -> str:
        """Return the latest OTA status for entities and the custom panel."""
        return self.ota.message

    @property
    def capabilities(self) -> dict[str, Any]:
        """Return declared capabilities."""
        value = self.record.get("capabilities")
        if not isinstance(value, dict):
            return {}
        return {str(key): item for key, item in value.items()}

    def effective_settings(self) -> dict[str, Any]:
        """Return resolved settings for this satellite."""
        return self.manager.effective_settings(self.device_id)

    async def async_send(
        self, message_type_value: str, payload: dict[str, Any] | None = None
    ) -> bool:
        """Send a JSON command to the device."""
        return await self.async_send_json(envelope(message_type_value, payload or {}))

    async def async_send_json(self, message: dict[str, Any]) -> bool:
        """Send a complete JSON envelope."""
        websocket = self.websocket
        if websocket is None or websocket.closed:
            return False
        try:
            async with self.send_lock:
                if websocket.closed:
                    return False
                await websocket.send_str(_compact_json(message))
            return True
        except (ConnectionError, RuntimeError) as err:
            self.last_error = text(err) or type(err).__name__
            return False

    async def async_send_bytes(self, data: bytes) -> bool:
        """Send one binary media frame over the authenticated device socket."""
        websocket = self.websocket
        if websocket is None or websocket.closed or not data:
            return False
        try:
            async with self.send_lock:
                if websocket.closed:
                    return False
                await websocket.send_bytes(bytes(data))
            return True
        except (ConnectionError, RuntimeError) as err:
            self.last_error = text(err) or type(err).__name__
            return False

    async def async_request(
        self,
        message_type_value: str,
        payload: dict[str, Any] | None = None,
        *,
        timeout: float = 3.0,
    ) -> dict[str, Any]:
        """Send a command and wait for its firmware result message."""
        if not self.connected:
            raise RuntimeError(f"{self.name} is offline")
        message = envelope(message_type_value, payload or {})
        request_id = text(message.get("id"))
        future: asyncio.Future[dict[str, Any]] = (
            asyncio.get_running_loop().create_future()
        )
        self.pending_requests[request_id] = future
        if not await self.async_send_json(message):
            self.pending_requests.pop(request_id, None)
            raise RuntimeError(f"Unable to send {message_type_value} to {self.name}")
        try:
            async with asyncio.timeout(max(0.25, timeout)):
                return await future
        finally:
            self.pending_requests.pop(request_id, None)

    def resolve_request(self, payload: dict[str, Any]) -> bool:
        """Resolve a pending command from its reply_to token."""
        request_id = text(payload.get("reply_to"))
        future = self.pending_requests.pop(request_id, None)
        if future is None or future.done():
            return False
        future.set_result(dict(payload))
        return True

    def fail_pending_requests(self) -> None:
        """Fail request waiters when the firmware transport closes."""
        for future in self.pending_requests.values():
            if not future.done():
                future.set_exception(RuntimeError(f"{self.name} disconnected"))
        self.pending_requests.clear()

    def add_audio(self, data: bytes) -> None:
        """Queue microphone audio without blocking the WebSocket reader."""
        if not data:
            return
        try:
            self.audio_queue.put_nowait(data)
        except asyncio.QueueFull:
            with contextlib.suppress(asyncio.QueueEmpty):
                self.audio_queue.get_nowait()
            self.audio_drops += 1
            with contextlib.suppress(asyncio.QueueFull):
                self.audio_queue.put_nowait(data)

    def finish_audio(self) -> None:
        """End the active microphone stream."""
        try:
            self.audio_queue.put_nowait(None)
        except asyncio.QueueFull:
            with contextlib.suppress(asyncio.QueueEmpty):
                self.audio_queue.get_nowait()
            with contextlib.suppress(asyncio.QueueFull):
                self.audio_queue.put_nowait(None)

    def reset_audio(self) -> None:
        """Clear stale microphone frames."""
        while True:
            try:
                self.audio_queue.get_nowait()
            except asyncio.QueueEmpty:
                break

    def clear_wake_verifier_statistics(self) -> None:
        """Clear the bridge-side STT counters for this satellite."""
        self.wake_verifier_count = 0
        self.wake_verifier_rejections = 0
        self.wake_verifier_fail_open = 0
        self.wake_verifier_last: dict[str, Any] = {}

    def record_wake_verifier_result(self, result: dict[str, Any]) -> None:
        """Record one server-side wake-verifier decision."""
        self.wake_verifier_count += 1
        if not bool(result.get("accepted")):
            self.wake_verifier_rejections += 1
        if not bool(result.get("available", True)):
            self.wake_verifier_fail_open += 1
        self.wake_verifier_last = _json_copy(result, {})
        self.notify()

    def settings_generation(self) -> int:
        """Return the latest settings generation reported by the firmware."""
        status = self.last_status if isinstance(self.last_status, dict) else {}
        live = (
            status.get("live_settings")
            if isinstance(status.get("live_settings"), dict)
            else {}
        )
        return max(
            0,
            _as_int(status.get("settings_generation")),
            _as_int(live.get("wake_settings_generation")),
        )

    def note_settings_status(self) -> None:
        """Confirm a sent settings payload from a newer firmware generation."""
        if (
            self.settings_last_push
            and self.settings_generation() > self.settings_push_baseline
            and self.settings_sync_state in {"sending", "sent", "timeout"}
        ):
            self.settings_sync_state = "confirmed"
            self.settings_sync_message = "Satellite confirmed the live settings."
            self.settings_last_confirmed = time.time()

    def add_log(self, level: str, message: str, *, kind: str = "log") -> None:
        """Append a device log entry."""
        self.logs.append(
            {
                "ts": time.time(),
                "level": level or "info",
                "message": message,
                "type": kind,
            }
        )

    def notify(self) -> None:
        """Notify all entities backed by this runtime."""
        self.manager.notify_runtime(self)

    async def async_play_url(
        self,
        url: str,
        *,
        tts_kind: str = "response",
        state_after: str = "",
        timeout: float = 300.0,
    ) -> bool:
        """Play a URL and wait for the satellite to report completion."""
        if not self.connected:
            raise RuntimeError(f"{self.name} is offline")
        loop = asyncio.get_running_loop()
        waiter: asyncio.Future[bool] = loop.create_future()
        self.playback_waiters.append(waiter)
        payload: dict[str, Any] = {"url": url, "tts_kind": tts_kind}
        if state_after:
            payload["state_after"] = state_after
        if not await self.async_send("play.url", payload):
            with contextlib.suppress(ValueError):
                self.playback_waiters.remove(waiter)
            raise RuntimeError(f"Unable to send playback to {self.name}")
        try:
            async with asyncio.timeout(timeout):
                ok = await waiter
                if not ok:
                    raise RuntimeError(f"Playback failed on {self.name}")
                return True
        finally:
            with contextlib.suppress(ValueError):
                self.playback_waiters.remove(waiter)

    def playback_finished(self, ok: bool, error: str = "") -> None:
        """Resolve the oldest pending playback waiter."""
        if not ok and text(error) == "do not disturb is active":
            # Expected while DND is on: the firmware refuses non-critical audio.
            self.add_log(
                "info",
                "Playback skipped: Do Not Disturb is active.",
                kind="playback.finished",
            )
        elif not ok:
            detail = text(error) or "The satellite did not provide an error message."
            message = f"Voice playback failed: {detail}"
            self.add_log("error", message, kind="playback.finished")
            _LOGGER.warning("%s on %s", message, self.name)
        resolved_waiter = False
        while self.playback_waiters:
            waiter = self.playback_waiters.popleft()
            if not waiter.done():
                waiter.set_result(ok)
                resolved_waiter = True
                break
        # Pipeline TTS is sent without a waiter, and its completion must return
        # the Assist entity to idle. Announcements have their own waiter and the
        # base AssistSatelliteEntity updates state after async_announce returns.
        if not resolved_waiter and self.assist_entity is not None:
            self.assist_entity.voice_playback_finished()
            with contextlib.suppress(Exception):
                self.assist_entity.tts_response_finished()
        self.notify()

    def fail_playback_waiters(self) -> None:
        """Fail pending announcements when the satellite disconnects."""
        while self.playback_waiters:
            waiter = self.playback_waiters.popleft()
            if not waiter.done():
                waiter.set_result(False)

    def public_snapshot(self) -> dict[str, Any]:
        """Return panel-safe device state."""
        status = self.last_status if isinstance(self.last_status, dict) else {}
        transport = (
            status.get("transport") if isinstance(status.get("transport"), dict) else {}
        )
        live = (
            status.get("live_settings")
            if isinstance(status.get("live_settings"), dict)
            else {}
        )
        wake_engine = (
            status.get("wake_engine")
            if isinstance(status.get("wake_engine"), dict)
            else {}
        )
        device_verifier = (
            wake_engine.get("verifier")
            if isinstance(wake_engine.get("verifier"), dict)
            else {}
        )
        effective = self.effective_settings()
        desired_settings = (
            self.manager.firmware_settings(self.device_id)
            if self.server_base_url
            else firmware_payload(
                effective,
                board=self.board,
                capabilities=self.capabilities,
            )
        )
        desired_wake_word = text(desired_settings.get("wake_word"))
        active_wake_word = text(wake_engine.get("active_wake_word"))
        active_model_source = text(wake_engine.get("active_model_source"))
        if desired_wake_word == "custom_url":
            wake_model_matches = bool(
                active_model_source == "url"
                and text(wake_engine.get("active_model_url"))
                == text(desired_settings.get("wake_word_url"))
            )
        else:
            wake_model_matches = bool(
                desired_wake_word and active_wake_word == desired_wake_word
            )
        verifier_checks = max(
            self.wake_verifier_count,
            _as_int(device_verifier.get("completed")),
        )
        verifier_rejections = min(
            verifier_checks,
            max(
                self.wake_verifier_rejections,
                _as_int(device_verifier.get("rejections")),
            ),
        )
        verifier_fail_open = min(
            verifier_checks,
            max(
                self.wake_verifier_fail_open,
                _as_int(device_verifier.get("fail_open")),
            ),
        )
        available = self.manager.firmware.info_for_board(
            self.firmware_catalog_target, self.capabilities
        )
        installed = self.firmware_version
        latest = text(available.get("firmware_version"))
        return {
            "device_id": self.device_id,
            "name": self.name,
            "board": self.board,
            "firmware_target": self.firmware_target,
            "board_key": board_manifest_key(self.firmware_catalog_target),
            "room": self.room,
            "firmware_version": installed,
            "connected": self.connected,
            "remote": self.remote,
            "last_seen": self.last_seen,
            "last_error": self.last_error,
            "capabilities": self.capabilities,
            "wake_family": wake_family_for(
                capabilities=self.capabilities,
                board=self.board,
            ),
            "state": text(status.get("state"))
            or ("idle" if self.connected else "offline"),
            "wifi_rssi": status.get("wifi_rssi"),
            "network": network_snapshot(
                status, connected=self.connected, remote=self.remote
            ),
            "free_heap": status.get("free_heap"),
            "uptime_s": status.get("uptime_s"),
            "xmos_doa": status.get("xmos_doa")
            if isinstance(status.get("xmos_doa"), dict)
            else {},
            "xmos_firmware": status.get("xmos_firmware")
            if isinstance(status.get("xmos_firmware"), dict)
            else {},
            "transport": transport,
            "applied_settings": live,
            "settings_sync": {
                "state": self.settings_sync_state,
                "message": self.settings_sync_message,
                "generation": self.settings_generation(),
                "last_push": self.settings_last_push,
                "last_confirmed": self.settings_last_confirmed,
                "push_count": self.settings_push_count,
            },
            "wake_model": {
                "ready": bool(wake_engine.get("ready")),
                "desired": desired_wake_word,
                "active": active_wake_word,
                "active_label": text(wake_engine.get("active_wake_label")),
                "source": active_model_source,
                "matches": wake_model_matches,
                "downloading": bool(wake_engine.get("custom_download_running")),
                "download_failures": _as_int(
                    wake_engine.get("custom_download_failures")
                ),
                "last_error": text(wake_engine.get("last_error")),
                "desired_wake_sound_enabled": bool(
                    desired_settings.get("wake_sound_enabled")
                ),
                "wake_sound_enabled": (
                    bool(live.get("wake_sound_enabled"))
                    if "wake_sound_enabled" in live
                    else None
                ),
            },
            "settings": effective,
            "overrides": dict(self.record.get("overrides") or {}),
            "pipeline_id": text(self.record.get("pipeline_id")),
            "vad_sensitivity": text(self.record.get("vad_sensitivity")) or "default",
            "audio_drops": self.audio_drops,
            "media_session": dict(self.media_session),
            "intercom": self.manager.intercom.device_snapshot(self),
            "trainer_capture": _trainer_capture_snapshot(status),
            "room_verifier": _room_verifier_snapshot(wake_engine, self.connected),
            "wake_verifier": {
                "supported": (
                    "wake_verifier_mode" in live
                    or bool(self.capabilities.get("wake_verifier") or self.capabilities.get("wake_audio_streaming_version"))
                    or bool(device_verifier)
                    or bool(self.wake_verifier_last)
                ),
                "count": verifier_checks,
                "accepted": max(0, verifier_checks - verifier_rejections),
                "rejections": verifier_rejections,
                "fail_open": verifier_fail_open,
                "last": dict(self.wake_verifier_last),
                "server": {
                    "count": self.wake_verifier_count,
                    "accepted": max(
                        0,
                        self.wake_verifier_count
                        - self.wake_verifier_rejections
                        - self.wake_verifier_fail_open,
                    ),
                    "rejections": self.wake_verifier_rejections,
                    "fail_open": self.wake_verifier_fail_open,
                },
                "device": dict(device_verifier),
                "mode": text(effective.get("wake_verifier_mode")) or "off",
                "applied_mode": text(live.get("wake_verifier_mode")),
                "target_phrase": self.manager.wake_verifier_phrase(self),
                "pipeline": self.manager.pipeline_info(self),
            },
            "ota": {
                "in_progress": self.ota_in_progress,
                "progress": self.ota_progress,
                "message": self.ota_message,
                "stage": self.ota.stage,
                "stage_count": self.ota.stage_count,
            },
            "firmware": {
                **available,
                "installed_version": installed,
                "update_available": bool(
                    latest and version_tuple(latest) > version_tuple(installed)
                ),
            },
            "logs": list(self.logs)[-80:],
        }


class TaterSatelliteManager:
    """Own satellite connections, settings, credentials, and firmware."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self.data: dict[str, Any] = {}
        self.runtimes: dict[str, SatelliteRuntime] = {}
        # Settings resolved once per entity refresh; None outside a refresh.
        self._settings_cache: dict[str, dict[str, Any]] | None = None
        self.firmware = FirmwareCatalog(hass)
        self.wake_word_catalog = WakeWordCatalog(async_get_clientsession(hass))
        self.trainer = TrainerLinkManager(self)
        self.media = TaterMediaCoordinator(self)
        self.reply_playback = ReplyPlayback(self)
        self.intercom = TaterIntercomCoordinator(self)
        self.sat_chat = TaterSatChatCoordinator(self)
        self.display_panels = TaterDisplayPanelCoordinator(self)
        self.bluetooth = TaterBluetoothProxyManager(self)
        self.tater_assistant = MiniTaterRuntime(self)
        self.dashboard_studio = DashboardStudio(self)
        self.wake_arbitrator = WakeArbitrator()
        self.awareness = AwarenessCoordinator(self)
        self.doorbell = DoorbellCoordinator(self)
        self._save_lock = asyncio.Lock()
        self._pairing_code = ""
        self._pairing_expires = 0.0
        self._pairing_failed_attempts = 0
        self._pairing_failed_guesses: set[bytes] = set()
        self._auth_failures = AuthFailureTracker()
        self._pairing_claimed_device = ""
        self._pairing_claimed_hardware = ""
        self._pairing_retry_device_token = ""
        self._pairing_retry_expires = 0.0
        self._platforms: dict[str, tuple[EntityFactory, AddEntitiesCallback]] = {}
        self._assets_root = Path(hass.config.path("tater_satellite", "assets"))
        self._shutting_down = False

    async def async_setup(self) -> None:
        """Load persistent state and prepare services."""
        loaded = await self.store.async_load()
        self.data = loaded if isinstance(loaded, dict) else {}
        raw_global_settings = (
            dict(self.data.get("global_settings"))
            if isinstance(self.data.get("global_settings"), dict)
            else {}
        )
        self.data.setdefault("global_settings", dict(DEFAULT_SETTINGS))
        self.data["global_settings"] = normalize_settings(
            self.data.get("global_settings")
        )
        migrated_wake_families = False
        stored_families = self.data.get("wake_family_settings")
        if not isinstance(stored_families, dict):
            stored_families = {}
            migrated_wake_families = True
        legacy_echo_values = (
            stored_families.get("echo")
            if isinstance(stored_families.get("echo"), dict)
            else raw_global_settings
        )
        legacy_echo_oww_only = (
            text(legacy_echo_values.get("wake_detector_mode")).lower() == "oww"
        )
        global_settings = self.data["global_settings"]
        explicit_echo_mode = any(
            key in raw_global_settings
            for key in (
                "wake_detector_mode",
                "wake_mww_enabled",
                "wake_oww_enabled",
                "wake_nww_enabled",
            )
        )
        echo_mode = str(global_settings.get("wake_detector_mode") or "mww_oww")
        if (
            not explicit_echo_mode
            and global_settings.get("wake_word") == "custom_url"
        ):
            # Preserve an existing custom MWW on upgrade. The user can switch
            # Echo devices to Dual after selecting its matching wake bundle.
            echo_mode = "mww"
        family_defaults = {
            "mww": {**global_settings, "wake_detector_mode": "mww"},
            "echo": {**global_settings, "wake_detector_mode": echo_mode},
        }
        normalized_families: dict[str, dict[str, Any]] = {}
        for family in sorted(WAKE_FAMILIES):
            raw_family = stored_families.get(family)
            if not isinstance(raw_family, dict):
                raw_family = family_defaults[family]
                migrated_wake_families = True
            normalized_family = normalize_wake_family_settings(
                family,
                raw_family,
                base=global_settings,
            )
            if normalized_family != raw_family:
                migrated_wake_families = True
            normalized_families[family] = normalized_family
        if not bool(self.data.get(_UNIFIED_WAKE_SETTINGS_MIGRATION_KEY)):
            echo_profile = normalized_families["echo"]
            mww_profile = normalized_families["mww"]
            selected = echo_profile
            if not _wake_profile_uses_custom_model(
                echo_profile
            ) and _wake_profile_uses_custom_model(mww_profile):
                # Preserve an explicitly selected ESP/MWW custom model when
                # the old Echo row was still using the built-in default.
                selected = {
                    **mww_profile,
                    "wake_detector_mode": "mww",
                    "wake_mww_enabled": True,
                    "wake_oww_enabled": False,
                    "wake_nww_enabled": False,
                }
            elif (
                legacy_echo_oww_only
                and text(selected.get("oww_wake_word")).lower() == "custom_url"
                and text(selected.get("oww_wake_word_url"))
            ):
                # The old OWW-only row stored the bundle but did not need its
                # MWW manifest. Resolve that matching half before turning the
                # profile into the shared OWW-with-MWW-fallback mode so the
                # two firmware families cannot diverge on the wake phrase.
                try:
                    bundle = await self._async_wake_bundle(
                        text(selected.get("oww_wake_word_url"))
                    )
                except ValueError as err:
                    _LOGGER.warning(
                        "Could not migrate the standalone openWakeWord bundle; "
                        "falling back to the existing MWW profile: %s",
                        err,
                    )
                    fallback = (
                        mww_profile
                        if _wake_profile_uses_custom_model(mww_profile)
                        else selected
                    )
                    selected = {
                        **fallback,
                        "wake_detector_mode": "mww",
                        "wake_mww_enabled": True,
                        "wake_oww_enabled": False,
                        "wake_nww_enabled": False,
                    }
                else:
                    selected = {
                        **selected,
                        "wake_detector_mode": "oww",
                        "wake_mww_enabled": False,
                        "wake_oww_enabled": True,
                        "wake_nww_enabled": False,
                        "wake_word": "custom_url",
                        "wake_word_url": bundle["manifest_url"],
                        "wake_model_asset_id": "",
                        "wake_model_revision": bundle["wake_model_revision"],
                        "oww_model_revision": bundle["oww_model_revision"],
                    }
            normalized_families["echo"] = normalize_wake_family_settings(
                "echo",
                selected,
                base=global_settings,
            )
            self.data[_UNIFIED_WAKE_SETTINGS_MIGRATION_KEY] = True
            migrated_wake_families = True
        # Echo remains the persisted canonical row because it can represent
        # MWW, OWW, and Dual. Keep an MWW-only mirror for compatibility.
        normalized_families["mww"] = normalize_wake_family_settings(
            "mww",
            normalized_families["echo"],
            base=global_settings,
        )
        self.data["wake_family_settings"] = normalized_families
        self.data.setdefault("devices", {})
        for record in self.data["devices"].values():
            if not isinstance(record, dict) or not isinstance(
                record.get("overrides"), dict
            ):
                continue
            cleaned = {
                key: value
                for key, value in record["overrides"].items()
                if key not in SHARED_WAKE_MODEL_SETTING_KEYS
            }
            if cleaned != record["overrides"]:
                record["overrides"] = cleaned
                migrated_wake_families = True
        self.data.setdefault("assets", {})
        self.data.setdefault("bluetooth_devices", {})
        self.tater_assistant.setup()
        self.media.setup()
        self.trainer.setup()
        if (
            global_settings.get("wake_word") == "custom_url"
            and text(global_settings.get("wake_word_url"))
            and not text(global_settings.get("wake_model_asset_id"))
            and text(global_settings.get("wake_verifier_phrase_url"))
            != text(global_settings.get("wake_word_url"))
        ):
            phrase = await self._async_wake_phrase_from_url(
                text(global_settings.get("wake_word_url"))
            )
            global_settings["wake_verifier_phrase"] = phrase
            global_settings["wake_verifier_phrase_url"] = text(
                global_settings.get("wake_word_url")
            )
            await self.async_save()
        elif migrated_wake_families:
            await self.async_save()
        await self.hass.async_add_executor_job(
            self._assets_root.mkdir, 0o755, True, True
        )
        await self.firmware.async_setup()
        self.entry.async_create_background_task(
            self.hass,
            self.wake_word_catalog.async_refresh(),
            "tater_satellite_wake_word_catalog",
        )
        for device_id, record in list(self.data["devices"].items()):
            if not isinstance(record, dict):
                continue
            safe_id = _safe_device_id(device_id)
            if not safe_id:
                continue
            self.runtimes[safe_id] = SatelliteRuntime(self, safe_id, record)
            self._sync_firmware_room(self.runtimes[safe_id], text(record.get("room")))
        self.entry.async_on_unload(
            async_track_time_interval(
                self.hass,
                self._async_push_display_clocks,
                timedelta(seconds=DISPLAY_CLOCK_INTERVAL_SECONDS),
            )
        )
        self.entry.async_on_unload(
            self.hass.bus.async_listen(
                dr.EVENT_DEVICE_REGISTRY_UPDATED,
                self._async_device_registry_updated,
            )
        )
        self.entry.async_on_unload(
            self.hass.bus.async_listen(
                ar.EVENT_AREA_REGISTRY_UPDATED,
                self._async_area_registry_updated,
            )
        )
        await self.awareness.async_start()
        await self.doorbell.async_start()
        with contextlib.suppress(Exception):
            await self.firmware.async_refresh()

    async def async_shutdown(self) -> None:
        """Close all device connections."""
        self._shutting_down = True
        self.wake_arbitrator.shutdown()
        self.tater_assistant.shutdown()
        await self.doorbell.async_shutdown()
        await self.awareness.async_shutdown()
        await self.bluetooth.async_shutdown()
        await self.sat_chat.async_shutdown()
        await self.display_panels.async_shutdown()
        await self.intercom.async_shutdown()
        await self.media.async_shutdown()
        for runtime in tuple(self.runtimes.values()):
            runtime.finish_audio()
            runtime.fail_playback_waiters()
            runtime.fail_pending_requests()
            websocket = runtime.websocket
            if websocket is not None and not websocket.closed:
                with contextlib.suppress(Exception):
                    await websocket.close(code=1001, message=b"HA stopping")
            runtime.connected = False

    async def async_save(self) -> None:
        """Persist manager data."""
        async with self._save_lock:
            await self.store.async_save(self.data)

    def wake_arbitration_settings(self) -> dict[str, Any]:
        """Return bridge-only arbitration settings, separate from firmware."""
        return normalize_arbitration_settings(self.data.get("wake_arbitration"))

    async def async_set_wake_arbitration_settings(
        self, values: dict[str, Any]
    ) -> dict[str, Any]:
        """Validate and persist settings without sending anything to satellites."""
        # Validate the patch before merging so malformed requests cannot erase
        # existing settings or introduce arbitrary firmware/provider options.
        normalize_arbitration_settings(values, strict=True)
        settings = normalize_arbitration_settings(
            {**self.wake_arbitration_settings(), **values}, strict=True
        )
        self.data["wake_arbitration"] = settings
        await self.async_save()
        return settings

    def public_base_url(self) -> str:
        """Return the local Home Assistant URL satellites should use."""
        return get_url(
            self.hass,
            allow_internal=True,
            allow_external=True,
            prefer_external=False,
        ).rstrip("/")

    def start_pairing(self) -> dict[str, Any]:
        """Generate a short-lived pairing code."""
        code = f"{secrets.randbelow(1_000_000):06d}"
        self._pairing_code = code
        self._pairing_expires = time.time() + PAIRING_CODE_TTL_SECONDS
        self._pairing_failed_attempts = 0
        self._pairing_failed_guesses.clear()
        self._pairing_claimed_device = ""
        self._pairing_claimed_hardware = ""
        self._pairing_retry_device_token = ""
        self._pairing_retry_expires = 0.0
        return self.pairing_snapshot()

    def pairing_snapshot(self) -> dict[str, Any]:
        """Return current pairing state."""
        active = bool(
            self._pairing_code
            and self._pairing_expires > time.time()
            and not self._pairing_claimed_device
        )
        code = self._pairing_code if active else ""
        return {
            "active": active,
            "code": f"{code[:3]}-{code[3:]}" if code else "",
            "expires_at": self._pairing_expires if active else 0,
            "claimed_device": self._pairing_claimed_device,
        }

    def _pairing_matches(self, supplied: str) -> bool:
        normalized = normalize_pairing_code(supplied)
        return bool(
            self._pairing_code
            and self._pairing_expires > time.time()
            and not self._pairing_claimed_device
            and hmac.compare_digest(normalized, self._pairing_code)
        )

    def _auth_token(self, request: web.Request) -> str:
        token = text(request.headers.get("X-Tater-Token"))
        if token:
            return token
        auth = text(request.headers.get("Authorization"))
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        return ""

    async def _reject_authentication(self, request: web.Request) -> tuple[bool, str]:
        """Limit distinct guesses and avoid reporting unchanged reconnects as new logins."""
        credential_key = rejected_credential_key(self._auth_token(request))
        if self._pairing_code and credential_key not in self._pairing_failed_guesses:
            self._pairing_failed_guesses.add(credential_key)
            self._pairing_failed_attempts += 1
            if self._pairing_failed_attempts >= PAIRING_MAX_FAILED_ATTEMPTS:
                # Invalidate before awaiting HA, including the first-handoff retry.
                self._pairing_code = ""
                self._pairing_expires = 0.0
                self._pairing_retry_device_token = ""
                self._pairing_retry_expires = 0.0
                _LOGGER.warning(
                    "Satellite pairing code invalidated after %s different failed guesses; "
                    "start a new pairing session in Tater Satellites",
                    PAIRING_MAX_FAILED_ATTEMPTS,
                )
        # This cache survives a new pairing session, but the per-session guess
        # budget above does not. Remember before awaiting HA so concurrent
        # reconnects cannot report the same typo several times.
        if self._auth_failures.is_new_failure(
            request.remote or "", credential_key, now=time.monotonic()
        ):
            await process_wrong_login(request)
        return False, ""

    async def _authenticate(
        self,
        request: web.Request,
        device_id: str,
        hello: dict[str, Any],
    ) -> tuple[bool, str]:
        supplied = self._auth_token(request)
        devices = self.data["devices"]
        record = devices.get(device_id)
        if isinstance(record, dict):
            expected = text(record.get("token_hash"))
            if (
                expected
                and supplied
                and hmac.compare_digest(expected, _token_hash(supplied))
            ):
                if self._pairing_claimed_device == device_id:
                    self._pairing_retry_device_token = ""
                    self._pairing_retry_expires = 0.0
                process_success_login(request)
                return True, ""
            retry_token = pairing_retry_token(
                supplied_code=supplied,
                pairing_code=self._pairing_code,
                claimed_device_id=self._pairing_claimed_device,
                claimed_hardware_id=self._pairing_claimed_hardware,
                device_token=self._pairing_retry_device_token,
                retry_expires_at=self._pairing_retry_expires,
                device_id=device_id,
                hardware_id=message_payload(hello).get("hardware_id"),
                now=time.time(),
            )
            if retry_token:
                process_success_login(request)
                return True, retry_token
            return await self._reject_authentication(request)

        if not self._pairing_matches(supplied):
            return await self._reject_authentication(request)

        new_token = secrets.token_urlsafe(32)
        payload = message_payload(hello)
        record = {
            "token_hash": _token_hash(new_token),
            "name": text(payload.get("device_name")) or device_id,
            "board": text(payload.get("board")),
            "firmware_target": text(payload.get("firmware_target")),
            "hardware_id": normalize_hardware_id(payload.get("hardware_id")),
            "firmware_version": text(payload.get("firmware_version")),
            "room": text(payload.get("room")),
            "capabilities": (
                dict(payload["capabilities"])
                if isinstance(payload.get("capabilities"), dict)
                else {}
            ),
            "overrides": {},
            "pipeline_id": "",
            "vad_sensitivity": "default",
            "paired_at": time.time(),
        }
        devices[device_id] = record
        runtime = SatelliteRuntime(self, device_id, record)
        self.runtimes[device_id] = runtime
        self._pairing_claimed_device = device_id
        self._pairing_claimed_hardware = record["hardware_id"]
        self._pairing_retry_device_token = new_token
        self._pairing_retry_expires = time.time() + PAIRING_RETRY_GRACE_SECONDS
        await self.async_save()
        self._sync_firmware_room(runtime, runtime.room)
        self._add_runtime_entities(runtime)
        process_success_login(request)
        return True, new_token

    def register_platform(
        self,
        platform: str,
        factory: EntityFactory,
        async_add_entities: AddEntitiesCallback,
    ) -> None:
        """Register an entity factory and add existing satellites."""
        self._platforms[platform] = (factory, async_add_entities)
        for runtime in self.runtimes.values():
            self._add_runtime_platform(runtime, platform)

    def _add_runtime_platform(self, runtime: SatelliteRuntime, platform: str) -> None:
        if platform in runtime.created_platforms:
            return
        row = self._platforms.get(platform)
        if row is None:
            return
        factory, add_entities = row
        entities = factory(runtime)
        runtime.created_platforms.add(platform)
        if entities:
            # Supply a complete default ID: HA 2026.11 otherwise prepends the
            # area to a device name which commonly already contains that room.
            # Registry lookup by unique_id still preserves all existing IDs.
            for entity in entities:
                if not getattr(entity, "entity_id", None):
                    key = str(entity.unique_id or "").removeprefix(f"{runtime.device_id}_")
                    entity.entity_id = f"{platform}.{slugify(f'{runtime.name} {key}')}"
            add_entities(entities)

    def _add_runtime_entities(self, runtime: SatelliteRuntime) -> None:
        for platform in self._platforms:
            self._add_runtime_platform(runtime, platform)

    def notify_runtime(self, runtime: SatelliteRuntime) -> None:
        """Schedule entity state refreshes for one runtime."""
        # Every entity reads the effective settings while computing its state,
        # so resolve them once for the whole refresh instead of per read.
        self._settings_cache = {}
        try:
            for entity in runtime._entities:
                if getattr(entity, "hass", None) is not None:
                    with contextlib.suppress(Exception):
                        entity.async_write_ha_state()
            self.media.notify()
        finally:
            self._settings_cache = None

    def _registry_device(self, device_id: str) -> dr.DeviceEntry | None:
        """Return the Home Assistant device registry entry for a satellite."""
        dev_reg = dr.async_get(self.hass)
        identifier = (DOMAIN, device_id)
        # HA 2026.11 deprecates async_get_device and reports usage on every call;
        # its per-config-entry lookup is a plain index read. Older HA lacks it.
        by_identifier = getattr(dev_reg, "async_get_device_by_identifier", None)
        if callable(by_identifier):
            return by_identifier(identifier, self.entry.entry_id)
        return dev_reg.async_get_device(identifiers={identifier})

    @callback
    def _async_device_registry_updated(
        self, event: Event[dr.EventDeviceRegistryUpdatedData]
    ) -> None:
        """Write explicit HA name/area edits onto capable satellites."""
        data = event.data
        action = data.get("action")
        if action not in {"create", "update"}:
            return
        changes = data.get("changes") or {}
        if action == "update" and not {"area_id", "name_by_user"}.intersection(changes):
            return
        registry_id = text(data.get("device_id"))
        if not registry_id:
            return
        try:
            for runtime in list(self.runtimes.values()):
                device = self._registry_device(runtime.device_id)
                if device and device.id == registry_id:
                    if action == "update" and runtime.record.get("capabilities", {}).get("identity_update") is True:
                        name = device.name_by_user or runtime.name
                        area = ar.async_get(self.hass).async_get_area(device.area_id) if device.area_id else None
                        room = area.name if area else ""
                        if room.casefold() == runtime.room.casefold():
                            room = runtime.room
                        if name != runtime.name or room != runtime.room:
                            self.hass.async_create_task(self._async_registry_identity_change(runtime, name, room))
                        return
                    if action == "update" and "area_id" not in changes:
                        return
                    self._sync_firmware_room(runtime, runtime.room)
                    runtime.notify()
                    return
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Could not refresh satellite area", exc_info=True)

    @callback
    def _async_area_registry_updated(
        self, event: Event[ar.EventAreaRegistryUpdatedData]
    ) -> None:
        """Rematch firmware rooms when their assigned HA area is renamed."""
        data = event.data
        # Removing an area clears area_id on its devices first, which fires
        # device registry updates, so only a rename needs handling here.
        if data.get("action") != "update":
            return
        area_id = text(data.get("area_id"))
        if not area_id:
            return
        try:
            for runtime in list(self.runtimes.values()):
                device = self._registry_device(runtime.device_id)
                if device and device.area_id == area_id:
                    if runtime.record.get("capabilities", {}).get("identity_update") is True:
                        area = ar.async_get(self.hass).async_get_area(area_id)
                        if area and area.name != runtime.room:
                            self.hass.async_create_task(self._async_registry_identity_change(runtime, runtime.name, area.name))
                        continue
                    self._sync_firmware_room(runtime, runtime.room)
                    runtime.notify()
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Could not refresh satellite areas", exc_info=True)

    async def _async_registry_identity_change(self, runtime: SatelliteRuntime, name: str, room: str) -> None:
        """Confirm HA device edits on the hardware, rolling back failed edits."""
        try:
            await self.async_set_device_identity(runtime.device_id, {"device_name": name, "room": room})
        except (KeyError, ValueError, RuntimeError, TimeoutError) as err:
            runtime.last_error = f"Name and room were not confirmed: {err}"
            runtime.add_log("warning", runtime.last_error)
            ir.async_create_issue(
                self.hass, DOMAIN, f"identity_{runtime.device_id}",
                is_fixable=False, severity=ir.IssueSeverity.WARNING,
                translation_key="identity_update_failed",
                translation_placeholders={"name": runtime.name, "error": str(err)},
            )
            self._sync_confirmed_name(runtime)
            self._sync_firmware_room(runtime, runtime.room)
            runtime.notify()
            _LOGGER.warning("Could not update satellite identity: %s", err)

    def _sync_confirmed_name(self, runtime: SatelliteRuntime) -> None:
        """Refresh the HA device label while preserving entity IDs."""
        device = self._registry_device(runtime.device_id)
        if not device:
            return
        changes = {}
        if getattr(device, "name", runtime.name) != runtime.name:
            changes["name"] = runtime.name
        if getattr(device, "name_by_user", None) is not None and device.name_by_user != runtime.name:
            changes["name_by_user"] = runtime.name
        if changes:
            dr.async_get(self.hass).async_update_device(device.id, **changes)

    async def async_set_device_identity(self, device_id: str, values: dict[str, Any]) -> dict[str, Any]:
        """Persist name/room on the satellite before updating local metadata."""
        name = identity_text(values.get("device_name"), required=True)
        room = identity_text(values.get("room"), required=False)
        runtime = self.runtimes[device_id]
        if runtime.capabilities.get("identity_update") is not True:
            raise ValueError("Update this satellite's firmware to change its name and room")
        async with runtime.identity_lock:
            if not runtime.connected:
                raise RuntimeError("Connect this satellite before changing its name and room")
            try:
                result = await runtime.async_request("identity.set", {"device_name": name, "room": room}, timeout=10.0)
            except TimeoutError as err:
                raise RuntimeError("Satellite did not confirm saving its name and room; refresh before retrying") from err
            if result.get("ok") is not True:
                raise RuntimeError(text(result.get("error")) or "Satellite could not save its name and room")
            confirmed_name = identity_text(result.get("device_name"), required=True)
            confirmed_room = identity_text(result.get("room"), required=False)
            await self._update_record_from_hello(runtime, {"device_name": confirmed_name, "room": confirmed_room})
            if runtime.last_error.startswith("Name and room were not confirmed:"):
                runtime.last_error = ""
            ir.async_delete_issue(self.hass, DOMAIN, f"identity_{runtime.device_id}")
            runtime.notify()
            return runtime.public_snapshot()

    def _apply_firmware_room(self, device_id: str, room: str) -> None:
        """Move an existing satellite device to the room its firmware reports."""
        device = self._registry_device(device_id)
        if not device:
            # A new device picks up the room through DeviceInfo.suggested_area.
            return
        room = text(room)
        area = ar.async_get(self.hass).async_get_or_create(room) if room else None
        area_id = area.id if area else None
        if device.area_id != area_id:
            dr.async_get(self.hass).async_update_device(device.id, area_id=area_id)

    def _sync_firmware_room(self, runtime: SatelliteRuntime, room: str) -> None:
        """Apply a firmware-reported room to the HA device without raising."""
        try:
            self._apply_firmware_room(runtime.device_id, room)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "Could not move %s to the %s area: %s", runtime.name, room, err
            )

    def attach_entity(self, runtime: SatelliteRuntime, entity: Any) -> None:
        """Track an entity for state updates."""
        runtime._entities.append(entity)

    def effective_settings(self, device_id: str) -> dict[str, Any]:
        """Resolve global settings and per-device overrides."""
        cache = self._settings_cache
        if cache is not None:
            if device_id not in cache:
                cache[device_id] = self._resolve_settings(device_id)
            return dict(cache[device_id])
        return self._resolve_settings(device_id)

    def _resolve_settings(self, device_id: str) -> dict[str, Any]:
        runtime = self.runtimes.get(device_id)
        overrides = (
            runtime.record.get("overrides")
            if runtime is not None and isinstance(runtime.record.get("overrides"), dict)
            else {}
        )
        family = wake_family_for(
            capabilities=runtime.capabilities if runtime is not None else {},
            board=runtime.board if runtime is not None else "",
        )
        resolved = merged_settings(
            self.data.get("global_settings"),
            overrides,
            self.wake_family_settings(family),
        )
        if runtime is not None and board_is_echo_screen(runtime.board):
            for key, value in ECHO_SCREEN_DEFAULTS.items():
                if key not in overrides:
                    resolved[key] = value
        if runtime is not None:
            for key, value in speaker_defaults_for(runtime.board).items():
                if key not in overrides:
                    resolved[key] = value
        return resolved

    def _adopt_reported_device_activation(
        self, runtime: SatelliteRuntime, status: dict[str, Any]
    ) -> bool:
        """Adopt setup choices until the bridge has an explicit preference."""
        if not supports_activation_controls(runtime.board, runtime.capabilities):
            return False
        if status.get("error") or status.get("ok") is False:
            return False
        reported = status.get("settings") if isinstance(status.get("settings"), dict) else status
        overrides = dict(runtime.record.get("overrides") or {})
        values = {key: reported[key] for key in DEVICE_ACTIVATION_KEYS if key in reported and key not in overrides}
        if not values:
            return False
        patch = normalize_settings(values, partial=True)
        overrides.update(patch)
        runtime.record["overrides"] = overrides
        if self._settings_cache is not None:
            self._settings_cache.pop(runtime.device_id, None)
        self.store.async_delay_save(lambda: self.data, 1.0)
        return True

    def _adopt_reported_device_volume(
        self, runtime: SatelliteRuntime, status: dict[str, Any]
    ) -> bool:
        """Keep physical satellite volume changes in Home Assistant."""
        if status.get("error") or status.get("ok") is False:
            return False
        device_change = text(status.get("source")).lower() == "device"
        # A physical control delta is authoritative even when compact firmware
        # status cannot acknowledge the complete settings profile. Ordinary
        # status still waits for confirmation so stale boot volume cannot
        # overwrite a newer value being sent by Home Assistant.
        if not device_change and runtime.settings_sync_state != "confirmed":
            return False
        live = status.get("live_settings")
        if not isinstance(live, dict):
            live = status.get("settings")
        if not isinstance(live, dict):
            live = status if device_change else {}
        if "volume_percent" not in live:
            return False
        try:
            reported_volume = float(live["volume_percent"])
            if isinstance(live["volume_percent"], bool) or not (
                0 <= reported_volume <= 100 and reported_volume.is_integer()
            ):
                return False
        except (TypeError, ValueError, OverflowError):
            return False
        volume = int(reported_volume)
        if volume == int(runtime.effective_settings().get("volume_percent") or 0):
            return False
        overrides = (
            dict(runtime.record.get("overrides"))
            if isinstance(runtime.record.get("overrides"), dict)
            else {}
        )
        overrides["volume_percent"] = volume
        runtime.record["overrides"] = overrides
        if self._settings_cache is not None:
            self._settings_cache.pop(runtime.device_id, None)
        self.store.async_delay_save(lambda: self.data, 1.0)
        return True

    def _adopt_reported_device_equalizer(
        self, runtime: SatelliteRuntime, payload: dict[str, Any], *, only_if_missing: bool = False
    ) -> bool:
        """Keep accepted local EQ choices through reconnects and bridge restarts."""
        if runtime.capabilities.get("eq_presets") is not True:
            return False
        if payload.get("error") or payload.get("ok") is False:
            return False
        overrides = dict(runtime.record.get("overrides") or {})
        if only_if_missing and EQUALIZER_SETTING_KEYS & overrides.keys():
            return False
        values = reported_equalizer(payload.get("settings"), runtime.effective_settings())
        if values is None or all(overrides.get(key) == value for key, value in values.items()):
            return False
        overrides.update(values)
        runtime.record["overrides"] = overrides
        if self._settings_cache is not None:
            self._settings_cache.pop(runtime.device_id, None)
        self.store.async_delay_save(lambda: self.data, 1.0)
        return True

    def _adopt_reported_device_text_style(
        self, runtime: SatelliteRuntime, payload: dict[str, Any]
    ) -> bool:
        """Keep an accepted local screen choice scoped to this satellite."""
        if not supports_screen_text_style(runtime.board, runtime.capabilities):
            return False
        if (
            runtime.settings_sync_state != "confirmed"
            or payload.get("error")
            or payload.get("ok") is False
        ):
            return False
        live = payload.get("settings")
        if not isinstance(live, dict):
            return False
        style = live.get("screen_text_style")
        if not isinstance(style, str) or style not in {"smooth", "matrix"}:
            return False
        overrides = (
            dict(runtime.record.get("overrides"))
            if isinstance(runtime.record.get("overrides"), dict)
            else {}
        )
        if overrides.get("screen_text_style") == style:
            return False
        overrides["screen_text_style"] = style
        runtime.record["overrides"] = overrides
        self.store.async_delay_save(lambda: self.data, 1.0)
        return True

    def _asset_url(
        self,
        asset_id: str,
        filename_key: str,
        *,
        base_url: str,
    ) -> str:
        assets = self.data.get("assets")
        row = assets.get(asset_id) if isinstance(assets, dict) else None
        if not isinstance(row, dict):
            return ""
        filename = text(row.get(filename_key))
        token = text(row.get("token"))
        if not filename or not token:
            return ""
        # Relative model references keep the manifest directory, but lose its query.
        return (
            f"{base_url.rstrip('/')}{API_BASE_PATH}/assets/"
            f"{asset_id}/{token}/{filename}"
        )

    def firmware_settings(self, device_id: str) -> dict[str, Any]:
        """Build firmware settings, resolving uploaded assets to signed URLs."""
        settings = self.effective_settings(device_id)
        model_asset = text(settings.get("wake_model_asset_id"))
        sound_asset = text(settings.get("wake_sound_asset_id"))
        runtime = self.runtimes.get(device_id)
        base_url = (
            runtime.server_base_url
            if runtime is not None and runtime.server_base_url
            else self.public_base_url()
        )
        if settings.get("wake_word") == "custom_url" and model_asset:
            settings["wake_word_url"] = self._asset_url(
                model_asset,
                "manifest_filename",
                base_url=base_url,
            )
            assets = self.data.get("assets")
            model_row = (
                assets.get(model_asset) if isinstance(assets, dict) else None
            )
            settings["wake_model_revision"] = (
                text(model_row.get("sha256")) if isinstance(model_row, dict) else ""
            )
        if settings.get("wake_sound") == "custom" and sound_asset:
            settings["wake_sound_url"] = self._asset_url(
                sound_asset,
                "filename",
                base_url=base_url,
            )
        board = runtime.board if runtime is not None else ""
        local_time_seconds: int | None = None
        if board_is_s3_screen(board):
            local_now = dt_util.now()
            local_time_seconds = (
                (local_now.hour * 60 * 60)
                + (local_now.minute * 60)
                + local_now.second
            )
        # Preserve firmware setup choices through the first handshake.
        overrides = (runtime.record.get("overrides") or {}) if runtime is not None else {}
        for key in DEVICE_ACTIVATION_KEYS:
            if key not in overrides:
                settings.pop(key, None)
        payload = firmware_payload(
            settings,
            board=board,
            capabilities=runtime.capabilities if runtime is not None else {},
            local_time_seconds=local_time_seconds,
            utc_offset_seconds=_local_utc_offset_seconds(),
        )
        legacy_bundle = self.data.get("wake_bundle_legacy_manifest")
        if (
            isinstance(legacy_bundle, dict)
            and text(legacy_bundle.get("token"))
            and not model_asset
            and base_url
            and payload.get("wake_word") == "custom_url"
            and payload.get("wake_word_url") == settings.get("wake_bundle_manifest_url")
            and payload.get("wake_model_revision") == legacy_bundle.get("revision")
        ):
            token = legacy_bundle["token"]
            payload["wake_word_url"] = f"{base_url.rstrip('/')}{API_BASE_PATH}/wake-package/{token}/manifest.json"
        payload["output_channel_mode"] = self.media.output_channel_mode(device_id)
        if runtime is not None and runtime.capabilities.get("wake_audio_streaming_version") == 1:
            payload["wake_audio_streaming"] = True
            # Atom needs its full bounded history tail for phrase STT.
            payload["wake_verifier_window_ms"] = 1500
        elif runtime is not None and runtime.capabilities.get("wake_audio_streaming_version") in {2, 3}:
            payload["wake_audio_streaming"] = True
            payload["wake_audio_streaming_version"] = runtime.capabilities["wake_audio_streaming_version"]
        return payload

    def _remember_legacy_bundle(self, profile: dict[str, Any] | None) -> None:
        profile = profile or {}
        manifest = profile.get("legacy_manifest")
        revision = profile.get("wake_model_revision")
        if not isinstance(manifest, dict) or not revision:
            self.data.pop("wake_bundle_legacy_manifest", None)
            return
        current = self.data.get("wake_bundle_legacy_manifest")
        if not isinstance(current, dict) or current.get("revision") != revision or current.get("manifest") != manifest:
            self.data["wake_bundle_legacy_manifest"] = {
                "manifest": manifest, "revision": revision, "token": secrets.token_urlsafe(24),
            }

    def legacy_wake_bundle_manifest(self, token: str) -> dict[str, Any] | None:
        row = self.data.get("wake_bundle_legacy_manifest")
        if isinstance(row, dict) and token and token.isascii() and hmac.compare_digest(text(row.get("token")), token):
            manifest = row.get("manifest")
            if isinstance(manifest, dict):
                return manifest
        return None

    async def async_push_display_clock(self, runtime: SatelliteRuntime) -> bool:
        """Send Home Assistant's local clock to an Echo screen satellite."""
        if not runtime.connected or not supports_display_clock(runtime.capabilities):
            return False
        return await runtime.async_send(
            "display.weather",
            display_clock_payload(
                dt_util.utcnow(),
                dt_util.get_default_time_zone(),
                self.hass.config.time_zone,
            ),
        )

    async def _async_push_display_clocks(self, _now: datetime) -> None:
        """Refresh every connected screen clock, including UTC offset changes."""
        for runtime in tuple(self.runtimes.values()):
            await self.async_push_display_clock(runtime)
        # A DND window is evaluated with the offset in the last settings push,
        # so a daylight-saving change needs a fresh push.
        offset = _local_utc_offset_seconds()
        for runtime in tuple(self.runtimes.values()):
            if (
                runtime.connected
                and supports_do_not_disturb(runtime.capabilities)
                and runtime.settings_utc_offset != offset
            ):
                await self.async_push_settings(runtime)

    async def async_push_settings(
        self,
        runtime: SatelliteRuntime,
    ) -> bool:
        """Push current live settings; track firmware confirmation asynchronously."""
        if not runtime.connected:
            runtime.settings_sync_state = "offline"
            runtime.settings_sync_message = (
                "Satellite is offline; settings will be sent when it reconnects."
            )
            return False

        runtime.settings_push_baseline = runtime.settings_generation()
        runtime.settings_last_push = time.time()
        runtime.settings_push_count += 1
        runtime.settings_sync_state = "sending"
        runtime.settings_sync_message = "Sending live settings to the satellite."
        settings = self.firmware_settings(runtime.device_id)
        messages = _settings_messages(
            settings,
            board=runtime.board,
            capabilities=runtime.capabilities,
        )
        sent = True
        for message in messages:
            if not await runtime.async_send_json(message):
                sent = False
                break
        if not sent:
            runtime.settings_sync_state = "failed"
            runtime.settings_sync_message = "The settings message could not be sent."
            runtime.notify()
            return False

        runtime.settings_utc_offset = settings.get("utc_offset_seconds")
        runtime.settings_sync_state = "sent"
        runtime.settings_sync_message = "Waiting for the satellite to confirm settings."
        runtime.notify()
        return True

    async def _async_wake_phrase_from_url(self, url: str) -> str:
        """Read the wake phrase from a microWakeWord JSON manifest."""
        value = text(url)
        if not value:
            return ""
        try:
            async with asyncio.timeout(3):
                response = await async_get_clientsession(self.hass).get(
                    value,
                    headers={"Accept": "application/json"},
                )
                async with response:
                    response.raise_for_status()
                    raw = await response.content.read(64 * 1024 + 1)
            if len(raw) > 64 * 1024:
                raise ValueError("wake manifest is larger than 64 KB")
            manifest = json.loads(raw)
            if not isinstance(manifest, dict):
                return ""
            return normalize_phrase(manifest.get("wake_word"))[:120].strip()
        except (TimeoutError, ValueError):
            return ""
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "Unable to read custom wake phrase from manifest: %s",
                type(err).__name__,
            )
            return ""

    @staticmethod
    def _global_override_keys(changed_keys: set[str]) -> set[str]:
        """Expand dependent settings that must move together across satellites."""
        keys = set(changed_keys) - {"ble_continuous_scan"}
        if keys.intersection(_WAKE_MODEL_SETTING_KEYS):
            keys.update(_WAKE_MODEL_SETTING_KEYS)
        if keys.intersection(_WAKE_SOUND_SETTING_KEYS):
            keys.update(_WAKE_SOUND_SETTING_KEYS)
        return keys

    def shared_wake_settings(self) -> dict[str, Any]:
        """Return the canonical wake profile shared by every satellite."""
        families = self.data.get("wake_family_settings")
        values = (
            families.get("echo")
            if isinstance(families, dict) and isinstance(families.get("echo"), dict)
            else {}
        )
        return normalize_wake_family_settings(
            "echo",
            values,
            base=normalize_settings(self.data.get("global_settings")),
        )

    def wake_family_settings(self, family: str) -> dict[str, Any]:
        """Project the shared wake profile for one firmware family."""
        token = text(family).lower()
        if token not in WAKE_FAMILIES:
            raise ValueError(f"Unsupported wake family: {family}")
        shared = self.shared_wake_settings()
        if token == "echo":
            return shared
        return normalize_wake_family_settings(
            "mww",
            shared,
            base=normalize_settings(self.data.get("global_settings")),
        )

    async def _async_wake_bundle(
        self,
        bundle_url: str,
        *,
        required_engine: str = "",
        nww_architecture: str = "cnn",
        allow_legacy: bool = False,
    ) -> dict[str, Any]:
        """Read a wake bundle, or a legacy MWW manifest in MWW mode."""
        url = normalize_wake_json_url(bundle_url)
        session = async_get_clientsession(self.hass)
        resolved = url
        try:
            async with asyncio.timeout(8):
                async with session.get(url) as response:
                    response.raise_for_status()
                    try:
                        raw = await response.content.readexactly(256 * 1024 + 1)
                    except asyncio.IncompleteReadError as err:
                        raw = err.partial
                    resolved = normalize_wake_json_url(str(getattr(response, "url", url)))
        except Exception as err:  # noqa: BLE001
            if allow_legacy and not url.split("?", 1)[0].lower().endswith(".wake-bundle.json"):
                # Keep legacy manifests usable when only the satellite can reach their host.
                return {"manifest_url": url}
            raise ValueError(
                f"Could not read the Tater wake bundle: {type(err).__name__}"
            ) from err
        if len(raw) > 256 * 1024:
            raise ValueError("The Tater wake bundle is larger than 256 KB.")
        try:
            payload = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as err:
            raise ValueError("The Tater wake bundle is not valid JSON.") from err
        if allow_legacy and isinstance(payload, dict) and payload.get("type") != "tater_wake_word_bundle":
            if not text(payload.get("model") or payload.get("model_url")):
                raise ValueError("The wake JSON does not contain a microWakeWord model.")
            return {
                "manifest_url": resolved,
                "wake_word": text(payload.get("wake_word") or payload.get("label")),
                "wake_model_revision": hashlib.sha256(raw).hexdigest(),
            }
        profile = parse_wake_bundle(
            payload,
            resolved,
            bytes(raw),
            required_engine=required_engine,
            nww_architecture=nww_architecture,
        )
        if profile.get("schema_version") == 1 and profile.get("manifest_url"):
            profile.update(
                await self._async_mww_profile_from_url(
                    text(profile.get("manifest_url"))
                )
            )
        return profile

    async def async_preview_wake_model(self, url: str) -> dict[str, Any]:
        """Read model capabilities without saving or applying satellite settings."""
        profile = await self._async_wake_bundle(url, required_engine="mww", allow_legacy=True)
        if not profile.get("wake_model_revision"):
            raise ValueError("The bridge could not read this wake JSON.")
        architectures = text(profile.get("nww_available_architectures"))
        return {
            "name": profile.get("wake_word") or "Custom wake model",
            "oww": bool(profile.get("bundle_has_oww")),
            "nww_architectures": architectures.split(",") if architectures else [],
            "boundary": bool(profile.get("wake_boundary_available")),
            "verifier": bool(profile.get("bundle_has_verifier")),
        }

    async def _async_mww_profile_from_url(self, manifest_url: str) -> dict[str, Any]:
        """Read calibration omitted by legacy schema-v1 wake bundles."""
        try:
            async with asyncio.timeout(4):
                async with async_get_clientsession(self.hass).get(
                    manifest_url,
                    headers={"Accept": "application/json"},
                ) as response:
                    response.raise_for_status()
                    raw = await response.content.read(64 * 1024 + 1)
            if len(raw) > 64 * 1024:
                return {}
            manifest = json.loads(raw)
            if not isinstance(manifest, dict):
                return {}
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "Unable to read legacy MWW profile metadata: %s",
                type(err).__name__,
            )
            return {}
        micro = manifest.get("micro") if isinstance(manifest.get("micro"), dict) else {}
        native = (
            manifest.get("tater_native")
            if isinstance(manifest.get("tater_native"), dict)
            else {}
        )
        try:
            threshold = max(
                0.01,
                min(
                    0.99,
                    float(
                        micro.get(
                            "probability_cutoff",
                            native.get("wake_threshold", 0.98),
                        )
                    ),
                ),
            )
        except (TypeError, ValueError):
            threshold = 0.98
        try:
            window = max(
                1,
                min(
                    10,
                    int(
                        float(
                            micro.get(
                                "sliding_window_size",
                                native.get("wake_sliding_window", 5),
                            )
                        )
                    ),
                ),
            )
        except (TypeError, ValueError):
            window = 5
        try:
            close_miss = max(
                0.01,
                min(0.99, float(native.get("close_miss_threshold", 0.81))),
            )
        except (TypeError, ValueError):
            close_miss = 0.81
        return {
            "wake_word": text(manifest.get("wake_word")),
            "wake_profile_threshold": round(threshold, 3),
            "wake_profile_sliding_window": window,
            "wake_profile_close_miss_threshold": round(close_miss, 3),
        }

    async def async_set_wake_family_settings(
        self,
        family: str,
        values: dict[str, Any],
        *,
        allow_catalog_only: bool = False,
    ) -> dict[str, Any]:
        """Save the shared wake profile and update every connected satellite."""
        token = text(family).lower()
        if token not in WAKE_FAMILIES:
            raise ValueError(f"Unsupported wake family: {family}")
        incoming = resolve_wake_word_source_values(
            values,
            allow_catalog_only=allow_catalog_only,
        )
        incoming = {
            key: value
            for key, value in incoming.items()
            if key in WAKE_FAMILY_SETTING_KEYS
        }
        current = self.shared_wake_settings()
        bundle_profile: dict[str, Any] | None = None
        # The old MWW endpoint remains accepted for linked trainers and older
        # clients, but it now selects MWW for the one shared profile.
        if token == "mww":
            incoming["wake_detector_mode"] = "mww"
        mode = text(
            incoming.get("wake_detector_mode") or current.get("wake_detector_mode")
        ).lower()
        if mode == "dual":
            mode = "mww_oww"
        if mode not in {"mww", "oww", "nww", "mww_oww", "mww_nww"}:
            mode = "mww_oww"
        companion_engine = (
            "oww" if mode in {"oww", "mww_oww"}
            else "nww" if mode in {"nww", "mww_nww"}
            else ""
        )
        if companion_engine:
            oww_source = text(
                incoming.get("oww_wake_word", current.get("oww_wake_word"))
            ).lower()
            oww_url = text(
                incoming.get("oww_wake_word_url", current.get("oww_wake_word_url"))
            )
            if oww_source == "custom_url":
                architecture = text(
                    incoming.get(
                        "nww_architecture",
                        current.get("nww_architecture") or "cnn",
                    )
                ).lower()
                bundle_profile = await self._async_wake_bundle(
                    oww_url,
                    required_engine=companion_engine,
                    nww_architecture=architecture,
                )
                incoming["oww_wake_word_url"] = bundle_profile["bundle_url"]
                incoming.update(
                    {
                        key: value
                        for key, value in bundle_profile.items()
                        if key in WAKE_FAMILY_SETTING_KEYS
                    }
                )
                incoming.update(
                    {
                        "wake_word": "custom_url",
                        "wake_word_url": bundle_profile["manifest_url"],
                        "wake_model_asset_id": "",
                        "wake_model_revision": bundle_profile[
                            "wake_model_revision"
                        ],
                    }
                )
            else:
                # Built-in companion modes always pair matching Hey Tater
                # models so MWW-only satellites keep the same phrase.
                incoming.update(
                    {
                        "wake_word": "hey_tater",
                        "wake_word_url": "",
                        "wake_model_asset_id": "",
                        "wake_model_revision": "",
                        "oww_wake_word": "hey_tater",
                        "oww_wake_word_url": "",
                        "oww_model_revision": "",
                        "nww_model_revision": "",
                        "nww_available_architectures": "cnn,gru",
                        "wake_bundle_schema_version": 0,
                        "wake_bundle_manifest_url": "",
                        "wake_boundary_available": False,
                        "wake_boundary_threshold": 0.0,
                        "wake_boundary_model_revision": "",
                        "wake_boundary_model_size_bytes": 0,
                        **{
                            key: DEFAULT_SETTINGS[key]
                            for key in (
                                "wake_profile_threshold",
                                "wake_profile_sliding_window",
                                "wake_profile_close_miss_threshold",
                                "oww_profile_threshold",
                                "oww_profile_patience",
                                "oww_profile_confirmation_threshold",
                                "oww_profile_confirmation_patience",
                                "nww_profile_threshold",
                                "nww_profile_patience",
                                "nww_cnn_profile_threshold",
                                "nww_cnn_profile_patience",
                                "nww_gru_profile_threshold",
                                "nww_gru_profile_patience",
                            )
                        },
                    }
                )
        else:
            selected_source = text(
                incoming.get("wake_word", current.get("wake_word"))
            ).lower()
            incoming.update(
                {
                    "wake_bundle_schema_version": 0,
                    "wake_bundle_manifest_url": "",
                    "wake_boundary_available": False,
                    "wake_boundary_threshold": 0.0,
                    "wake_boundary_model_revision": "",
                    "wake_boundary_model_size_bytes": 0,
                }
            )
            selected_url = text(incoming.get("wake_word_url", current.get("wake_word_url")))
            if (
                selected_source == "custom_url" and selected_url
                and not text(incoming.get("wake_model_asset_id", current.get("wake_model_asset_id")))
            ):
                if (
                    selected_url == text(current.get("wake_word_url"))
                    and current.get("wake_bundle_schema_version")
                    and text(current.get("oww_wake_word_url"))
                ):
                    selected_url = text(current["oww_wake_word_url"])
                bundle_profile = await self._async_wake_bundle(selected_url, required_engine="mww", allow_legacy=True)
                incoming.update({key: value for key, value in bundle_profile.items() if key in WAKE_FAMILY_SETTING_KEYS})
                incoming["wake_word"] = "custom_url"
                if bundle_profile.get("bundle_url"):
                    bundle_url = bundle_profile["bundle_url"]
                    incoming.update({"wake_word_url": bundle_url, "oww_wake_word": "custom_url", "oww_wake_word_url": bundle_url})
                else:
                    incoming["wake_word_url"] = bundle_profile["manifest_url"]
            elif selected_source != "custom_url":
                incoming.update(
                    {
                        key: DEFAULT_SETTINGS[key]
                        for key in (
                            "wake_profile_threshold",
                            "wake_profile_sliding_window",
                            "wake_profile_close_miss_threshold",
                            "oww_profile_threshold",
                            "oww_profile_patience",
                            "oww_profile_confirmation_threshold",
                            "oww_profile_confirmation_patience",
                            "nww_profile_threshold",
                            "nww_profile_patience",
                            "nww_cnn_profile_threshold",
                            "nww_cnn_profile_patience",
                            "nww_gru_profile_threshold",
                            "nww_gru_profile_patience",
                        )
                    }
                )
        incoming["wake_detector_mode"] = mode
        next_settings = normalize_wake_family_settings(
            "echo",
            {**current, **incoming},
            base=normalize_settings(self.data.get("global_settings")),
        )
        families = self.data.setdefault("wake_family_settings", {})
        families["echo"] = next_settings
        families["mww"] = normalize_wake_family_settings(
            "mww",
            next_settings,
            base=normalize_settings(self.data.get("global_settings")),
        )
        self.data[_UNIFIED_WAKE_SETTINGS_MIGRATION_KEY] = True
        self._remember_legacy_bundle(bundle_profile)

        verifier_phrase = ""
        verifier_phrase_url = ""
        custom_verifier_model = False
        if next_settings.get("wake_word") == "custom_url" and not text(
            next_settings.get("wake_model_asset_id")
        ):
            custom_verifier_model = True
            verifier_phrase_url = text(next_settings.get("wake_word_url"))
            verifier_phrase = normalize_phrase(
                (bundle_profile or {}).get("wake_word")
            )
            if not verifier_phrase:
                verifier_phrase = await self._async_wake_phrase_from_url(
                    verifier_phrase_url
                )

        changed_keys = {
            key for key, value in next_settings.items() if value != current.get(key)
        }
        for runtime in self.runtimes.values():
            if changed_keys:
                overrides = runtime.record.get("overrides")
                if isinstance(overrides, dict):
                    runtime.record["overrides"] = {
                        key: value
                        for key, value in overrides.items()
                        if key not in SHARED_WAKE_MODEL_SETTING_KEYS
                    }
            if verifier_phrase and verifier_phrase_url:
                runtime.record["wake_verifier_phrase"] = verifier_phrase
                runtime.record["wake_verifier_phrase_url"] = verifier_phrase_url
            elif not custom_verifier_model or text(
                runtime.record.get("wake_verifier_phrase_url")
            ) != verifier_phrase_url:
                runtime.record.pop("wake_verifier_phrase", None)
                runtime.record.pop("wake_verifier_phrase_url", None)

        await self.async_save()
        connected = [
            runtime
            for runtime in self.runtimes.values()
            if runtime.connected
        ]
        results = await asyncio.gather(
            *(self.async_push_settings(runtime) for runtime in connected),
            return_exceptions=True,
        )
        failed = [
            runtime.name
            for runtime, result in zip(connected, results, strict=True)
            if result is not True
        ]
        for runtime in self.runtimes.values():
            runtime.notify()
        if failed:
            raise RuntimeError(
                "Wake settings were saved, but they could not be sent to: "
                + ", ".join(failed)
            )
        return dict(next_settings)

    async def async_set_shared_wake_settings(
        self,
        values: dict[str, Any],
    ) -> dict[str, Any]:
        """Save the shared wake profile through the current public API."""
        return await self.async_set_wake_family_settings("echo", values)

    async def async_set_global_settings(self, values: dict[str, Any]) -> dict[str, Any]:
        """Save Voice Defaults and update every connected satellite."""
        return await self._async_set_global_setting_group(
            values,
            allowed_keys=VOICE_DEFAULT_SETTING_KEYS,
            label="Voice Defaults",
        )

    async def async_set_trainer_settings(
        self,
        values: dict[str, Any],
    ) -> dict[str, Any]:
        """Save trainer feedback settings through their dedicated API."""
        return await self._async_set_global_setting_group(
            values,
            allowed_keys=TRAINER_SETTING_KEYS,
            label="trainer",
        )

    def reset_wake_verifier_statistics(self) -> None:
        """Clear bridge-side STT verification history for every satellite."""
        for runtime in self.runtimes.values():
            runtime.clear_wake_verifier_statistics()
            runtime.notify()

    async def async_set_wake_verifier_mode(
        self, kind: str, mode: str, *, device_id: str = ""
    ) -> dict[str, Any]:
        """Apply a verifier mode to all satellites or set one override."""
        value: str | bool
        if kind == "room":
            key = "room_verifier_enabled"
            allowed = {"on", "off"}
            value = mode == "on"
        elif kind == "stt":
            key = "wake_verifier_mode"
            allowed = STT_VERIFIER_MODES
            value = mode
        else:
            raise ValueError("Choose on-device or STT verification.")
        if mode not in allowed and (not device_id or mode != "inherit"):
            raise ValueError("Choose a valid verifier mode.")
        if not device_id:
            return await self._async_set_global_setting_group(
                {key: value}, allowed_keys={key}, label="Wake verifier", reset_override_keys={key}
            )

        runtime = self.runtimes.get(device_id)
        if runtime is None:
            raise KeyError("Satellite not found")
        if kind == "room" and runtime.capabilities.get("room_verifier_toggle") is not True:
            raise ValueError("This satellite's firmware does not support on-device verifier control.")
        overrides = dict(runtime.record.get("overrides") or {})
        if mode == "inherit":
            overrides.pop(key, None)
        else:
            overrides[key] = value
        runtime.record["overrides"] = overrides
        await self.async_save()
        if runtime.connected and not await self.async_push_settings(runtime):
            raise RuntimeError(
                f"Settings were saved, but they could not be sent to {runtime.name}."
            )
        runtime.notify()
        return runtime.public_snapshot()

    async def async_set_wake_verifier_settings(
        self,
        values: dict[str, Any],
    ) -> dict[str, Any]:
        """Save STT wake-check settings through their dedicated API."""
        patch: dict[str, Any] = {}
        if "wake_verifier_mode" in values:
            mode = text(values["wake_verifier_mode"]).lower().replace("-", "_")
            if mode not in STT_VERIFIER_MODES:
                raise ValueError("Unsupported STT wake-check mode.")
            patch["wake_verifier_mode"] = mode
        if "wake_verifier_threshold" in values:
            try:
                threshold = float(values["wake_verifier_threshold"])
            except (TypeError, ValueError) as err:
                raise ValueError(
                    "STT match threshold must be between 50% and 100%."
                ) from err
            if not 0.5 <= threshold <= 1.0:
                raise ValueError(
                    "STT match threshold must be between 50% and 100%."
                )
            patch["wake_verifier_threshold"] = threshold
        for key, label in (
            ("wake_verifier_window_ms", "Verification audio window"),
            ("wake_verifier_timeout_ms", "Wake-check wait"),
        ):
            if key not in values:
                continue
            try:
                duration = float(values[key])
                if isinstance(values[key], bool) or not (
                    500 <= duration <= 2000 and duration.is_integer()
                ):
                    raise ValueError
            except (TypeError, ValueError, OverflowError) as err:
                raise ValueError(
                    f"{label} must be a whole number between 500 and 2000 ms."
                ) from err
            patch[key] = int(duration)
        return await self._async_set_global_setting_group(
            patch,
            allowed_keys=WAKE_VERIFIER_SETTING_KEYS,
            label="STT wake-check",
        )

    async def _async_set_global_setting_group(
        self,
        values: dict[str, Any],
        *,
        allowed_keys: set[str],
        label: str,
        reset_override_keys: set[str] | None = None,
    ) -> dict[str, Any]:
        """Save one allowlisted global settings form and push it live."""
        values = {
            key: value
            for key, value in (values or {}).items()
            if key in allowed_keys
        }
        if not values:
            raise ValueError(f"No {label} settings were provided.")
        current = normalize_settings(self.data.get("global_settings"))
        patch = normalize_settings(values, base=current, partial=True)
        if "wake_sound_url" in patch and text(patch.get("wake_sound_url")) != text(
            current.get("wake_sound_url")
        ):
            patch["wake_sound_asset_id"] = ""
        next_settings = normalize_settings({**current, **patch})
        changed_keys = {
            key for key, value in next_settings.items() if value != current.get(key)
        }
        override_keys = self._global_override_keys(changed_keys) | (reset_override_keys or set())
        self.data["global_settings"] = next_settings
        if override_keys:
            for runtime in self.runtimes.values():
                overrides = runtime.record.get("overrides")
                if isinstance(overrides, dict):
                    runtime.record["overrides"] = {
                        key: value
                        for key, value in overrides.items()
                        if key not in override_keys
                    }
        await self.async_save()
        connected = [runtime for runtime in self.runtimes.values() if runtime.connected]
        results = await asyncio.gather(
            *(self.async_push_settings(runtime) for runtime in connected),
            return_exceptions=True,
        )
        for runtime in self.runtimes.values():
            runtime.notify()
        failed = [
            runtime.name
            for runtime, result in zip(connected, results, strict=True)
            if result is not True
        ]
        if failed:
            raise RuntimeError(
                "Settings were saved, but they could not be sent to these satellites: "
                + ", ".join(failed)
            )
        return dict(self.data["global_settings"])

    async def async_publish_trainer_wake_word(
        self,
        wake_word: str,
        wake_word_url: str,
    ) -> dict[str, Any]:
        """Make a trainer-published wake word authoritative for every satellite."""
        bundle_url = text(wake_word_url)
        bundle_profile = await self._async_wake_bundle(bundle_url, required_engine="mww", allow_legacy=True)
        bundle_url = text(bundle_profile.get("bundle_url"))
        firmware_url = bundle_url or text(bundle_profile.get("manifest_url"))
        revision = text(bundle_profile.get("wake_model_revision")) or secrets.token_hex(
            16
        )
        profile_settings = {
            key: value
            for key, value in bundle_profile.items()
            if key in WAKE_FAMILY_SETTING_KEYS
        }
        if not bundle_url:
            profile_settings.update({
                "wake_bundle_schema_version": 0,
                "wake_bundle_manifest_url": "",
                "wake_boundary_available": False,
                "wake_boundary_threshold": 0.0,
                "wake_boundary_model_revision": "",
                "wake_boundary_model_size_bytes": 0,
            })
        current = normalize_settings(self.data.get("global_settings"))
        self.data["global_settings"] = normalize_settings(
            {
                **current,
                **profile_settings,
                "wake_word": "custom_url",
                "wake_word_url": firmware_url,
                "wake_model_revision": revision,
                "wake_model_asset_id": "",
                "wake_verifier_phrase": wake_word,
                "wake_verifier_phrase_url": firmware_url,
            }
        )
        families = self.data.setdefault("wake_family_settings", {})
        shared = normalize_wake_family_settings(
            "echo",
            {
                **self.shared_wake_settings(),
                **profile_settings,
                "wake_detector_mode": "mww",
                "wake_word": "custom_url",
                "wake_word_url": firmware_url,
                "wake_model_revision": revision,
                "wake_model_asset_id": "",
                "oww_wake_word": "custom_url" if bundle_url else "hey_tater",
                "oww_wake_word_url": bundle_url,
            },
            base=self.data["global_settings"],
        )
        families["echo"] = shared
        families["mww"] = normalize_wake_family_settings(
            "mww",
            shared,
            base=self.data["global_settings"],
        )
        self.data[_UNIFIED_WAKE_SETTINGS_MIGRATION_KEY] = True
        self._remember_legacy_bundle(bundle_profile)
        wake_override_keys = {
            "wake_word",
            "wake_word_url",
            "wake_model_revision",
            "wake_model_asset_id",
            "wake_verifier_phrase",
            "wake_verifier_phrase_url",
        }
        for runtime in self.runtimes.values():
            overrides = runtime.record.get("overrides")
            if isinstance(overrides, dict):
                runtime.record["overrides"] = {
                    key: value
                    for key, value in overrides.items()
                    if key not in wake_override_keys
                }
            runtime.record.pop("wake_verifier_phrase", None)
            runtime.record.pop("wake_verifier_phrase_url", None)
        await self.async_save()
        connected = [runtime for runtime in self.runtimes.values() if runtime.connected]
        results = await asyncio.gather(
            *(self.async_push_settings(runtime) for runtime in connected),
            return_exceptions=True,
        )
        for runtime in self.runtimes.values():
            runtime.notify()
        failed = [
            runtime.name
            for runtime, result in zip(connected, results, strict=True)
            if result is not True
        ]
        if failed:
            raise RuntimeError(
                "Wake word was saved, but it could not be sent to these satellites: "
                + ", ".join(failed)
            )
        return {
            "settings": dict(self.data["global_settings"]),
            "push": {
                "count": sum(result is True for result in results),
                "attempted": len(connected),
            },
            "wake_word_name": wake_word,
        }

    def _settings_schema(self) -> list[dict[str, Any]]:
        """Return the panel schema with Home Assistant entity choices filled in."""
        schema = _json_copy(SETTINGS_SCHEMA, [])
        for section in schema:
            for field in section.get("fields", []):
                if field.get("key") == "screen_climate_entity":
                    field["options"] = self.display_panels.climate_field_options()
                elif field.get("key") == "screen_room_temperature_entities":
                    field["options"] = (
                        self.display_panels.room_temperature_field_options()
                    )
                elif field.get("key") == "reply_playback_target":
                    field["options"] = self.reply_playback.options()
        return schema

    async def async_set_device_settings(
        self,
        device_id: str,
        values: dict[str, Any],
        *,
        pipeline_id: str | None = None,
        vad_sensitivity: str | None = None,
    ) -> dict[str, Any]:
        """Save per-satellite overrides and push them live."""
        runtime = self.runtimes.get(device_id)
        if runtime is None:
            raise KeyError("Satellite not found")
        existing = (
            dict(runtime.record.get("overrides"))
            if isinstance(runtime.record.get("overrides"), dict)
            else {}
        )
        existing = {
            key: value
            for key, value in existing.items()
            if key not in SHARED_WAKE_MODEL_SETTING_KEYS
        }
        base = self.effective_settings(device_id)
        if "reply_playback_target" in values:
            values = {
                **values,
                "reply_playback_target": self.reply_playback.validate_target(values["reply_playback_target"]),
            }
        device_values = {
            key: value
            for key, value in values.items()
            if key not in _GLOBAL_WAKE_VERIFIER_KEYS
            and key not in SHARED_WAKE_MODEL_SETTING_KEYS
        }
        if "ble_continuous_scan" in device_values and "ble_continuous_scan_mode" not in device_values:
            device_values["ble_continuous_scan_mode"] = "on" if normalize_settings(device_values)["ble_continuous_scan"] else "off"
        if (
            "tts_preferred_format" in device_values
            and "tts_preferred_format_mode" not in device_values
        ):
            device_values["tts_preferred_format_mode"] = normalize_settings(
                device_values, base=base
            )["tts_preferred_format"]
        if "wake_sound_url" in device_values and text(
            device_values.get("wake_sound_url")
        ) != text(base.get("wake_sound_url")):
            device_values["wake_sound_asset_id"] = ""
        patch = normalize_settings(device_values, base=base, partial=True)
        existing.update(patch)
        runtime.record["overrides"] = existing
        climate_changed = bool(
            {"screen_climate_entity", "screen_room_temperature_entities"} & set(patch)
        )
        if pipeline_id is not None:
            runtime.record["pipeline_id"] = text(pipeline_id)
        if vad_sensitivity is not None:
            value = text(vad_sensitivity).lower()
            runtime.record["vad_sensitivity"] = (
                value if value in {"default", "relaxed", "aggressive"} else "default"
            )
        await self.async_save()
        if climate_changed:
            await self.display_panels.async_refresh_runtime(runtime)
        if runtime.connected and not await self.async_push_settings(runtime):
            raise RuntimeError(
                f"Settings were saved, but they could not be sent to {runtime.name}."
            )
        runtime.notify()
        return runtime.public_snapshot()

    async def async_reset_device_settings(self, device_id: str) -> dict[str, Any]:
        """Remove all firmware setting overrides for one satellite."""
        runtime = self.runtimes.get(device_id)
        if runtime is None:
            raise KeyError("Satellite not found")
        runtime.record["overrides"] = {}
        runtime.record.pop("wake_verifier_phrase", None)
        runtime.record.pop("wake_verifier_phrase_url", None)
        runtime.record.pop("climate_entity_id", None)
        await self.async_save()
        await self.display_panels.async_refresh_runtime(runtime)
        if runtime.connected and not await self.async_push_settings(runtime):
            raise RuntimeError(
                f"Settings were reset, but they could not be sent to {runtime.name}."
            )
        runtime.notify()
        return runtime.public_snapshot()

    async def async_resync_settings(self, device_id: str) -> dict[str, Any]:
        """Force-send current settings using the same live path as Tater."""
        runtime = self.runtimes.get(device_id)
        if runtime is None:
            raise KeyError("Satellite not found")
        if not runtime.connected:
            raise RuntimeError(f"{runtime.name} is offline")
        if not await self.async_push_settings(runtime):
            raise RuntimeError(f"Live settings could not be sent to {runtime.name}.")
        return runtime.public_snapshot()

    async def async_upload_asset(
        self,
        kind: str,
        filename: str,
        label: str,
        data_b64: str,
    ) -> dict[str, Any]:
        """Validate and store a custom wake model or wake sound."""
        try:
            raw = base64.b64decode(data_b64, validate=True)
        except (ValueError, TypeError) as err:
            raise ValueError("Asset data is not valid base64") from err
        kind = text(kind).lower()
        if kind == "wake_model":
            if not raw or len(raw) > _MAX_MODEL_BYTES:
                raise ValueError("Wake model must be 512 KB or smaller")
            if len(raw) < 8 or raw[4:8] != b"TFL3":
                raise ValueError("Uploaded file is not a TensorFlow Lite model")
            extension = ".tflite"
        elif kind == "wake_sound":
            if not raw or len(raw) > _MAX_SOUND_BYTES:
                raise ValueError("Wake sound must be 512 KB or smaller")
            if len(raw) < 12 or raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
                raise ValueError("Uploaded wake sound must be a WAV file")
            extension = ".wav"
        else:
            raise ValueError("Unsupported asset kind")

        digest = hashlib.sha256(raw).hexdigest()
        asset_id = f"{kind}_{digest[:16]}"
        asset_dir = self._assets_root / asset_id
        safe_label = text(label)[:80] or Path(filename).stem or "Custom"
        asset_filename = f"{asset_id}{extension}"
        asset_path = asset_dir / asset_filename
        manifest_filename = f"{asset_id}.json"
        manifest_path = asset_dir / manifest_filename

        def write() -> None:
            asset_dir.mkdir(parents=True, exist_ok=True)
            asset_path.write_bytes(raw)
            if kind == "wake_model":
                manifest = {
                    "type": "micro",
                    "wake_word": safe_label,
                    "model": asset_filename,
                    "micro": {
                        "probability_cutoff": float(DEFAULT_SETTINGS["wake_threshold"]),
                        "sliding_window_size": int(
                            DEFAULT_SETTINGS["wake_sliding_window"]
                        ),
                    },
                    "tater_native": {
                        "close_miss_threshold": float(
                            DEFAULT_SETTINGS["close_miss_threshold"]
                        )
                    },
                }
                manifest_path.write_text(
                    json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
                )

        await self.hass.async_add_executor_job(write)
        row = {
            "id": asset_id,
            "kind": kind,
            "label": safe_label,
            "filename": asset_filename,
            "manifest_filename": (manifest_filename if kind == "wake_model" else ""),
            "sha256": digest,
            "size_bytes": len(raw),
            "token": secrets.token_urlsafe(24),
            "created_at": time.time(),
        }
        self.data["assets"][asset_id] = row
        await self.async_save()
        return dict(row)

    def asset_file(
        self, asset_id: str, filename: str, token: str
    ) -> tuple[Path, str] | None:
        """Resolve an uploaded asset by opaque token."""
        row = self.data.get("assets", {}).get(asset_id)
        if not isinstance(row, dict):
            return None
        expected = text(row.get("token"))
        if not expected or not token.isascii() or not hmac.compare_digest(expected, token):
            return None
        allowed = {
            text(row.get("filename")),
            text(row.get("manifest_filename")),
        }
        clean = Path(filename).name
        if clean not in allowed:
            return None
        path = self._assets_root / asset_id / clean
        if not path.is_file():
            return None
        content_type = (
            "application/json"
            if clean.endswith(".json")
            else ("audio/wav" if clean.endswith(".wav") else "application/octet-stream")
        )
        return path, content_type

    async def async_forget(self, device_id: str) -> None:
        """Forget an offline satellite, its credential, and its HA device.

        Only the registry device identified by ``(DOMAIN, device_id)`` is
        removed; HA drops that device's entities with it. Stereo pair and
        Bluetooth devices are never touched here.
        """
        runtime = self.runtimes.get(device_id)
        if runtime is None:
            raise KeyError("Satellite not found")
        if runtime.connected:
            raise RuntimeError("Disconnect the satellite before forgetting it")
        self.runtimes.pop(device_id, None)
        self.data["devices"].pop(device_id, None)
        ir.async_delete_issue(self.hass, DOMAIN, f"identity_{device_id}")
        await self.async_save()
        device = self._registry_device(device_id)
        if device is not None:
            dr.async_get(self.hass).async_remove_device(device.id)

    async def async_install_firmware(self, device_id: str) -> dict[str, Any]:
        """Prepare and command a board-matched OTA update."""
        runtime = self.runtimes.get(device_id)
        if runtime is None:
            raise KeyError("Satellite not found")
        if not runtime.connected:
            raise RuntimeError("Satellite is offline")
        target = runtime.firmware_catalog_target
        await self.firmware.async_refresh()
        plan = self.firmware.ota_plan_for_board(target, runtime.capabilities)
        initial_kind = text(plan.get("initial_kind")) or "ota"
        final_kind = text(plan.get("final_kind"))
        migration = (
            dict(plan.get("migration"))
            if isinstance(plan.get("migration"), dict)
            else {}
        )
        signed = await self.firmware.async_prepare(target, initial_kind)
        expected_version = text(
            self.firmware.info_for_board(target).get("firmware_version")
        )
        if not expected_version:
            raise RuntimeError("The firmware catalog did not report a target version")
        base_url = runtime.server_base_url or self.public_base_url()
        url = (
            f"{base_url}/api/tater/satellite/v1/firmware/file/"
            f"{signed.filename}?token={signed.token}"
        )
        final_command: dict[str, Any] = {}
        if final_kind:
            final_signed = await self.firmware.async_prepare(target, final_kind)
            final_url = (
                f"{base_url}/api/tater/satellite/v1/firmware/file/"
                f"{final_signed.filename}?token={final_signed.token}"
            )
            final_command = {
                "url": final_url,
                "sha256": final_signed.sha256,
                "size_bytes": final_signed.size_bytes,
            }
        attempt = runtime.ota.begin(
            expected_version,
            runtime.connection_generation,
            stage="system" if initial_kind == 'system' else "bridge" if migration else "final",
            expected_system_version=text(plan.get('system_version')),
            required_capability=migration.get("required_capability"),
            minimum_capability_version=int(
                migration.get("minimum_capability_version") or 0
            ),
            final_command=final_command,
        )
        runtime.notify()
        if not await runtime.async_send(
            "ota.system.url" if initial_kind == 'system' else "ota.url",
            {
                "url": url,
                "sha256": signed.sha256,
                "size_bytes": signed.size_bytes,
            },
        ):
            runtime.ota.fail("Unable to send OTA command")
            runtime.last_error = runtime.ota.message
            runtime.notify()
            raise RuntimeError("Unable to send OTA command")
        self.entry.async_create_background_task(
            self.hass,
            self._async_verify_ota_timeout(runtime, attempt),
            f"tater_satellite_ota_verify_{runtime.device_id}_{attempt}",
        )
        return {
            "ok": True,
            "url": url,
            "staged": bool(final_kind),
            "device": runtime.public_snapshot(),
        }

    async def _async_verify_ota_timeout(
        self,
        runtime: SatelliteRuntime,
        attempt: int,
    ) -> None:
        """Turn a missing post-reboot hello into a visible OTA failure."""
        await asyncio.sleep(OTA_VERIFY_TIMEOUT_SECONDS)
        if runtime.ota.expire(attempt):
            runtime.last_error = runtime.ota.message
            runtime.add_log("error", runtime.ota.message, kind="ota.status")
            runtime.notify()

    async def async_identify(self, device_id: str) -> None:
        """Speak an identification using the configured assistant's TTS voice."""
        runtime = self.runtimes.get(device_id)
        if runtime is None or not runtime.connected:
            raise RuntimeError("Satellite is offline")
        if runtime.assist_entity is None:
            raise RuntimeError("Satellite voice assistant is not ready")

        try:
            media_id = None
            if self.tater_assistant.settings().get("assistant_mode") == "tater":
                content_type, audio = await self.tater_assistant.async_synthesize(
                    _IDENTIFY_SATELLITE_TEXT, device_id=device_id,
                )
                if not audio:
                    raise RuntimeError("TTS returned no audio")
                clip_id = self.tater_assistant.store_clip(content_type, audio)
                base_url = runtime.server_base_url or self.public_base_url()
                media_id = f"{base_url}/api/tater/satellite/v1/tater/audio/{clip_id}"

            # With no media ID, Home Assistant synthesizes the message using
            # this satellite's selected pipeline, voice and audio format options.
            # Mini-Tater supplies its own generated clip instead. Both routes
            # use normal URL playback and wait for the satellite's result.
            await runtime.assist_entity.async_internal_announce(
                message=_IDENTIFY_SATELLITE_TEXT,
                media_id=media_id,
                preannounce=False,
            )
        except (HomeAssistantError, ClientError, OSError) as err:
            raise RuntimeError(f"Unable to identify {runtime.name}: {err}") from err

    def pipelines_snapshot(self) -> list[dict[str, str]]:
        """Return Assist pipeline ids and names."""
        return [
            {"id": pipeline.id, "name": pipeline.name}
            for pipeline in async_get_pipelines(self.hass)
        ]

    def pipeline_info(self, runtime: SatelliteRuntime) -> dict[str, Any]:
        """Return the Assist pipeline and STT engine selected for a satellite."""
        selected_id = text(runtime.record.get("pipeline_id")) or None
        try:
            pipeline = async_get_pipeline(self.hass, pipeline_id=selected_id)
        except PipelineNotFound:
            return {
                "id": selected_id or "",
                "name": "Unavailable",
                "stt_engine": "",
                "stt_language": "",
                "stt_ready": False,
            }
        return {
            "id": pipeline.id,
            "name": pipeline.name,
            "stt_engine": text(pipeline.stt_engine),
            "stt_language": text(pipeline.stt_language or pipeline.language),
            "stt_ready": bool(pipeline.stt_engine),
        }

    def wake_verifier_phrase(self, runtime: SatelliteRuntime) -> str:
        """Resolve the current wake phrase without maintaining alias lists."""
        settings = runtime.effective_settings()
        # Every companion package is validated against its MWW fallback, so
        # the MWW selector remains the canonical phrase identity in all modes.
        wake_word = text(settings.get("wake_word"))
        if wake_word and wake_word != "custom_url":
            return normalize_phrase(wake_word)

        asset_id = text(settings.get("wake_model_asset_id"))
        assets = self.data.get("assets")
        asset = assets.get(asset_id) if asset_id and isinstance(assets, dict) else None
        if isinstance(asset, dict):
            phrase = normalize_phrase(asset.get("label"))
            if phrase:
                return phrase

        effective_url = text(settings.get("wake_word_url"))
        device_phrase = normalize_phrase(runtime.record.get("wake_verifier_phrase"))
        device_phrase_url = text(runtime.record.get("wake_verifier_phrase_url"))
        if device_phrase and effective_url and effective_url == device_phrase_url:
            return device_phrase

        global_settings = normalize_settings(self.data.get("global_settings"))
        global_url = text(global_settings.get("wake_word_url"))
        phrase_url = text(global_settings.get("wake_verifier_phrase_url"))
        explicit = normalize_phrase(global_settings.get("wake_verifier_phrase"))
        if (
            explicit
            and effective_url
            and effective_url == global_url
            and effective_url == phrase_url
        ):
            return explicit

        trainer = self.trainer.status()
        trainer_url = text(trainer.get("last_wake_word_url"))
        if effective_url and effective_url == trainer_url:
            return normalize_phrase(trainer.get("last_wake_word"))
        return ""

    async def _async_handle_streamed_wake_audio(
        self, runtime: SatelliteRuntime, data: bytes, websocket: web.WebSocketResponse,
    ) -> None:
        from . import wake_audio_stream

        async def respond(kind: str, result: dict) -> None:
            try:
                async with runtime.send_lock:
                    if runtime.websocket is websocket and not websocket.closed:
                        await websocket.send_json(envelope(kind, result))
            except (ConnectionError, RuntimeError):
                pass

        try:
            if runtime.websocket is not websocket or websocket.closed:
                return
            if bytes(data[:4]) in {b"TWA2", b"TWA3"}:
                if runtime.capabilities.get("wake_audio_streaming_version") != (3 if data[:4] == b"TWA3" else 2):
                    raise ValueError("Chunked wake audio was not negotiated")
                state = getattr(runtime, "wake_audio_assembler", None)
                if state is None or state[0] is not websocket:
                    state = runtime.wake_audio_assembler = (websocket, wake_audio_stream.ChunkAssembler())
                events = state[1].feed(data)
                if events.get("verify"):
                    await self._async_handle_wake_verifier_packet(runtime, events["verify"], websocket)
                packet = events.get("capture")
                if packet is None:
                    return
            else:
                packet = wake_audio_stream.parse_packet(data)
        except ValueError as exc:
            request_id = int.from_bytes(data[8:12], "little") if len(data) >= 12 else 0
            if getattr(exc, "verification_failed", True):
                require_match = runtime.effective_settings().get("wake_verifier_mode") == "require_match"
                await respond("wake.verify.result", {
                    "request_id": request_id, "accepted": not require_match, "available": require_match,
                    "reason": "invalid_stream_blocked" if require_match else "invalid_stream_fail_open",
                })
            await respond("wake.capture.result", {"request_id": request_id, "ok": False, "reason": str(exc)})
            return

        async def upload() -> None:
            claimed = (runtime.websocket is websocket and not websocket.closed
                       and runtime.capabilities.get("wake_audio_streaming_version") == packet.get("streaming_version", 1)
                       and not getattr(runtime, "wake_capture_relay_running", False))
            result = {"request_id": packet["request_id"], "ok": False, "reason": "capture relay unavailable or busy"}
            if claimed:
                runtime.wake_capture_relay_running = True
                try:
                    from urllib.parse import urlsplit
                    settings = runtime.effective_settings()
                    target, headers, pcm = wake_audio_stream.capture_request(packet, text(settings.get("trainer_app_url")),
                        source_device=text(runtime.record.get("name")) or runtime.device_id,
                        fallback_host=urlsplit(runtime.server_base_url or self.public_base_url()).hostname or "127.0.0.1")
                    session = async_get_clientsession(self.hass)
                    async with session.post(target, data=pcm, headers=headers, timeout=ClientTimeout(total=10, connect=2)) as response:
                        response.raise_for_status()
                    result.update(ok=True, reason="uploaded")
                except Exception as exc:  # noqa: BLE001
                    result["reason"] = f"trainer upload failed: {type(exc).__name__}"
                finally:
                    runtime.wake_capture_relay_running = False
            await respond("wake.capture.result", result)
            _LOGGER.info("Streamed wake capture device=%s event=%s samples=%s ok=%s reason=%s",
                runtime.device_id, packet["capture_event"], packet["sample_count"], result["ok"], result["reason"])

        tasks = []
        if packet["verify"]:
            tasks.append(self._async_handle_wake_verifier_packet(runtime, wake_audio_stream.verifier_packet(packet), websocket))
        if packet["capture_event"]:
            tasks.append(upload())
        await asyncio.gather(*tasks)

    async def _async_handle_wake_verifier_packet(
        self,
        runtime: SatelliteRuntime,
        data: bytes,
        websocket: web.WebSocketResponse,
    ) -> None:
        """Verify one pre-wake audio clip without blocking the socket reader."""
        if bytes(data[:4]) in {b"TWA1", b"TWA2", b"TWA3"}:
            await self._async_handle_streamed_wake_audio(runtime, data, websocket)
            return
        settings = runtime.effective_settings()
        mode = text(settings.get("wake_verifier_mode")).lower()
        phrase = self.wake_verifier_phrase(runtime)
        enabled = mode in {"observe", "enforce", "require_match"}
        if not enabled:
            result = unavailable_result(
                data,
                "wake_verifier_disabled_fail_open",
                phrase=phrase,
                mode="off",
            )
        else:
            result = await async_verify_packet(
                self.hass,
                data,
                pipeline_id=text(runtime.record.get("pipeline_id")) or None,
                phrase=phrase,
                mode=mode,
                threshold=float(settings.get("wake_verifier_threshold") or 0.85),
                timeout_ms=int(settings.get("wake_verifier_timeout_ms") or 500),
            )

        try:
            async with runtime.send_lock:
                if runtime.websocket is not websocket or websocket.closed:
                    return
                device_result = {**result, "accepted": True} if mode == "observe" and result.get("enforce") else result
                await websocket.send_json(envelope("wake.verify.result", device_result))
        except (ConnectionError, RuntimeError):
            return
        if not enabled:
            return
        runtime.record_wake_verifier_result(result)
        _LOGGER.info(
            "Wake verifier device=%s request=%s mode=%s accepted=%s "
            "available=%s score=%.3f stt_ms=%.1f total_ms=%.1f "
            "transcript=%r reason=%s",
            runtime.device_id,
            result.get("request_id"),
            mode,
            bool(result.get("accepted")),
            bool(result.get("available")),
            float(result.get("score") or 0),
            float(result.get("stt_ms") or 0),
            float(result.get("total_ms") or 0),
            text(result.get("transcript")),
            text(result.get("reason")),
        )

    def snapshot(self) -> dict[str, Any]:
        """Return the complete management-panel payload."""
        assets = [
            {key: value for key, value in row.items() if key != "token"}
            for row in self.data.get("assets", {}).values()
            if isinstance(row, dict)
        ]
        return {
            "configured": True,
            "server_address": self.public_base_url(),
            "websocket_path": "/api/tater/satellite/v1/ws",
            "pairing": self.pairing_snapshot(),
            "trainer_link": {
                **self.trainer.status(),
                "pairing": self.trainer.pairing_snapshot(),
            },
            "global_settings": dict(self.data.get("global_settings") or {}),
            "shared_wake_settings": self.shared_wake_settings(),
            "wake_family_settings": {
                family: self.wake_family_settings(family)
                for family in sorted(WAKE_FAMILIES)
            },
            "settings_schema": self._settings_schema(),
            "assets": assets,
            "stereo_pairs": self.media.list_pairs(),
            "intercom": self.intercom.snapshot(),
            "sat_chat": self.sat_chat.snapshot(),
            "tater_assistant": self.tater_assistant.snapshot(),
            "wake_arbitration": {
                "settings": self.wake_arbitration_settings(),
                "fields": WAKE_ARBITRATION_FIELDS,
                **self.wake_arbitrator.snapshot(),
            },
            "awareness": self.awareness.snapshot(),
            "doorbell": self.doorbell.snapshot(),
            "bluetooth": self.bluetooth.snapshot(),
            "pipelines": self.pipelines_snapshot(),
            "firmware": self.firmware.snapshot(),
            "devices": [
                runtime.public_snapshot()
                for runtime in sorted(
                    self.runtimes.values(), key=lambda item: item.name.lower()
                )
            ],
        }

    async def _update_record_from_hello(
        self, runtime: SatelliteRuntime, payload: dict[str, Any]
    ) -> None:
        changed = False
        for key, source in (
            ("name", "device_name"),
            ("board", "board"),
            ("firmware_target", "firmware_target"),
            ("firmware_version", "firmware_version"),
        ):
            value = text(payload.get(source))
            if value and runtime.record.get(key) != value:
                runtime.record[key] = value
                changed = True
        # An explicitly cleared firmware room is unknown, never an HA override.
        # Missing room metadata preserves the last room reported by firmware.
        if "room" in payload:
            room = text(payload["room"])
            if runtime.record.get("room") != room:
                runtime.record["room"] = room
                changed = True
        capabilities = payload.get("capabilities")
        if isinstance(capabilities, dict) and capabilities != runtime.record.get(
            "capabilities"
        ):
            runtime.record["capabilities"] = dict(capabilities)
            changed = True
        # Firmware restores its saved EQ before hello. Adopt it before the
        # initial settings push only when HA has no EQ override for this device.
        if isinstance(payload.get("eq_settings"), dict) and self._adopt_reported_device_equalizer(
            runtime, {"settings": payload.get("eq_settings")}, only_if_missing=True
        ):
            changed = True
        if changed:
            await self.async_save()
        # Reconnects also repair older HA area overrides, even if the firmware
        # room itself has not changed. The firmware is the source of truth.
        self._sync_firmware_room(runtime, runtime.room)

        if runtime.record.get("capabilities", {}).get("identity_update") is True:
            self._sync_confirmed_name(runtime)

    async def _handle_text_message(
        self, runtime: SatelliteRuntime, message: dict[str, Any]
    ) -> None:
        kind = message_type(message)
        payload = message_payload(message)
        runtime.last_seen = time.time()
        if kind == "identity.result":
            if payload.get("ok") is True:
                try:
                    name = identity_text(payload.get("device_name"), required=True)
                    room = identity_text(payload.get("room"), required=False)
                except ValueError:
                    pass
                else:
                    await self._update_record_from_hello(runtime, {"device_name": name, "room": room})
                    if runtime.last_error.startswith("Name and room were not confirmed:"):
                        runtime.last_error = ""
                    ir.async_delete_issue(self.hass, DOMAIN, f"identity_{runtime.device_id}")
                    runtime.notify()
            runtime.resolve_request(payload)
            return
        if kind.endswith(".result") and runtime.resolve_request(payload):
            return
        # Bluetooth proxy traffic (advertisements arrive several times a
        # second) changes no entity state, so it must not refresh entities.
        if self.bluetooth.handle_message(runtime, kind, payload):
            return
        if self.media.handle_message(runtime, kind, payload):
            runtime.notify()
            return
        if kind.startswith("display.") and await self.display_panels.async_handle_message(
            runtime, kind, payload
        ):
            return
        if kind.startswith("sat_chat."):
            result = await self.sat_chat.async_handle_message(runtime, kind, payload)
            if result is not None:
                await runtime.async_send_json(
                    envelope(
                        f"{kind}.ack",
                        result,
                        message_id=text(message.get("id")),
                    )
                )
                return
        if kind == "status":
            assembly = getattr(runtime, "wake_audio_assembler", None)
            if assembly is not None:
                assembly[1].expire()
            runtime.last_status = payload
            self._adopt_reported_device_activation(runtime, payload)
            runtime.note_settings_status()
            self._adopt_reported_device_volume(runtime, payload)
            runtime.notify()
            return
        if kind == "settings.changed":
            self._adopt_reported_device_activation(runtime, payload)
            reported = (
                payload.get("settings")
                if isinstance(payload.get("settings"), dict)
                else payload
            )
            error = text(payload.get("error"))
            ok = bool(payload.get("ok", not error))
            if error or not ok:
                runtime.settings_sync_state = "failed"
                runtime.settings_sync_message = (
                    error or "Satellite rejected the live settings."
                )
                runtime.add_log(
                    "error",
                    runtime.settings_sync_message,
                    kind="settings.changed",
                )
            elif "wake_word" in reported:
                # Full settings acknowledgements include wake_word. Small
                # physical-control deltas must not overwrite sync diagnostics.
                runtime.settings_sync_state = "confirmed"
                runtime.settings_sync_message = (
                    "Satellite confirmed the live settings."
                )
                runtime.settings_last_confirmed = time.time()
            self._adopt_reported_device_volume(runtime, payload)
            self._adopt_reported_device_text_style(runtime, payload)
            self._adopt_reported_device_equalizer(runtime, payload)
            runtime.notify()
            return
        if kind in {"log", "ota.status"}:
            level = text(payload.get("level")) or (
                "error" if text(payload.get("status")) == "error" else "info"
            )
            message_text = text(payload.get("message"))
            if kind == "ota.status":
                status = text(payload.get("status")).lower()
                runtime.ota.apply_status(payload)
                if status in {"error", "failed"}:
                    runtime.last_error = runtime.ota.message
            runtime.add_log(level, message_text, kind=kind)
            runtime.notify()
            return
        if kind in {"voice.start", "audio.start"}:
            if is_intercom_request(payload):
                ok, error = self.intercom.start_capture(runtime, payload)
                await runtime.async_send_json(
                    envelope(
                        "voice.start.ack",
                        {"ok": ok, "error": error},
                        message_id=text(message.get("id")),
                    )
                )
                return
            ok = False
            if runtime.assist_entity is not None:
                ok = await runtime.assist_entity.async_device_voice_start(payload)
            await runtime.async_send_json(
                envelope(
                    "voice.start.ack",
                    {"ok": ok},
                    message_id=text(message.get("id")),
                )
            )
            return
        if kind == "voice.audio_boundary":
            if runtime.assist_entity is not None:
                runtime.assist_entity.device_audio_boundary(payload)
            return
        if kind in {"voice.stop", "audio.stop"}:
            capture = self.intercom.finish_capture(
                runtime,
                abort=bool(payload.get("abort")),
            )
            if capture is not None:
                await runtime.async_send_json(
                    envelope(
                        "voice.stop.ack",
                        {"ok": True},
                        message_id=text(message.get("id")),
                    )
                )
                if not capture.get("aborted"):
                    self.entry.async_create_background_task(
                        self.hass,
                        self.intercom.async_broadcast(runtime, capture),
                        f"tater_intercom_broadcast_{runtime.device_id}",
                    )
                return
            if runtime.assist_entity is not None:
                await runtime.assist_entity.async_device_voice_stop(payload)
            await runtime.async_send_json(
                envelope(
                    "voice.stop.ack",
                    {"ok": True},
                    message_id=text(message.get("id")),
                )
            )
            return
        if kind in {
            "announcement.finished",
            "playback.finished",
            "tts.finished",
        }:
            runtime.playback_finished(
                bool(payload.get("ok", True)),
                text(payload.get("error")),
            )
            await runtime.async_send_json(
                envelope(
                    "announcement.finished.ack",
                    {"ok": True},
                    message_id=text(message.get("id")),
                )
            )
            return
        if kind == "timer.event":
            # The satellite owns the countdown and alarm. Home Assistant keeps
            # only the transient mirror required by its built-in timer intents.
            runtime.add_log(
                "info",
                f"Timer {text(payload.get('event')) or 'event'}: "
                f"{text(payload.get('label')) or text(payload.get('id'))}",
                kind=kind,
            )
            await runtime.async_send_json(
                envelope(
                    "timer.event.ack",
                    {"ok": True},
                    message_id=text(message.get("id")),
                )
            )
            return
        if kind == "ping":
            await runtime.async_send_json(
                envelope(
                    "pong",
                    {"ok": True},
                    message_id=text(message.get("id")),
                )
            )

    async def async_handle_websocket(self, request: web.Request) -> web.StreamResponse:
        """Accept a firmware WebSocket connection."""
        # The firmware owns the RFC 6455 heartbeat and reconnect watchdog.
        # A second aiohttp heartbeat can expire while the ESP32 is streaming or
        # fetching TTS audio, causing a healthy completed turn to reconnect.
        websocket = web.WebSocketResponse(
            max_msg_size=max(MAX_TEXT_MESSAGE_BYTES, MAX_SAT_CHAT_FRAME_BYTES),
            autoclose=True,
        )
        await websocket.prepare(request)
        runtime: SatelliteRuntime | None = None
        try:
            first = await asyncio.wait_for(websocket.receive(), timeout=10)
            if first.type != WSMsgType.TEXT:
                await websocket.send_json(
                    envelope(
                        "error",
                        {"ok": False, "error": "First message must be hello"},
                    )
                )
                await websocket.close(code=1002)
                return websocket
            if len(first.data.encode("utf-8")) > MAX_TEXT_MESSAGE_BYTES:
                await websocket.close(code=1009)
                return websocket
            hello = parse_text_message(first.data)
            if message_type(hello) != "hello":
                await websocket.close(code=1002)
                return websocket
            payload = message_payload(hello)
            device_id = _safe_device_id(payload.get("device_id") or payload.get("id"))
            if not device_id:
                await websocket.close(code=1008)
                return websocket
            authorized, new_token = await self._authenticate(request, device_id, hello)
            if not authorized:
                await websocket.send_json(
                    envelope(
                        "error",
                        {
                            "ok": False,
                            "error": (
                                "Satellite is not paired. Start pairing in "
                                "Tater Satellites and enter that code during setup."
                            ),
                        },
                    )
                )
                await websocket.close(code=1008)
                return websocket

            # Finish the protocol handshake before replacing the previous
            # socket or updating registry and OTA state. The acknowledgement
            # may contain a newly paired device token that firmware must save
            # before its recovery watchdog can safely reconnect.
            ack_payload: dict[str, Any] = {
                "ok": True,
                "protocol": 1,
                "selector": device_id,
                "server": "home_assistant",
                "capabilities": {
                    "settings": True,
                    "state": True,
                    "led": True,
                    "play_url": True,
                    "voice_stream": True,
                    "pcm_binary": True,
                    "wake_verifier": True,
                    "timers": True,
                    "ota": True,
                    "media_player": True,
                    "sendspin_source": True,
                    "stereo_pairs": True,
                    "intercom": True,
                    "sat_chat": True,
                    "sat_chat_audio": True,
                },
            }
            if new_token:
                ack_payload["device_token"] = new_token
            await websocket.send_str(
                _compact_json(
                    envelope(
                        "hello.ack",
                        ack_payload,
                        message_id=text(hello.get("id")),
                    )
                )
            )

            runtime = self.runtimes[device_id]
            old_socket = runtime.websocket
            if old_socket is not None and not old_socket.closed:
                with contextlib.suppress(Exception):
                    await old_socket.close(code=1012, message=b"Replaced by reconnect")
            runtime.websocket = websocket
            runtime.wake_audio_assembler = None
            runtime.connected = True
            runtime.connection_generation += 1
            runtime.last_status = {}
            runtime.server_base_url = f"{request.scheme}://{request.host}".rstrip("/")
            runtime.remote = request.remote or (
                request.transport.get_extra_info("peername")[0]
                if request.transport and request.transport.get_extra_info("peername")
                else ""
            )
            runtime.last_seen = time.time()
            runtime.last_error = ""
            await self._update_record_from_hello(runtime, payload)
            self.bluetooth.async_connect_runtime(runtime)
            ota_was_in_progress = runtime.ota.in_progress
            if runtime.ota.stage in {'bridge', 'system'}:
                ready = (runtime.ota.system_reconnect_ready if runtime.ota.stage == 'system'
                         else runtime.ota.bridge_reconnect_ready)
                if ready(
                    runtime.connection_generation,
                    runtime.capabilities,
                ):
                    final_command = dict(runtime.ota.final_command)
                    if not final_command.get("url"):
                        runtime.ota.fail(
                            "The staged OTA completion artifact is missing."
                        )
                    else:
                        attempt = runtime.ota.begin_final(
                            runtime.connection_generation
                        )
                        if await runtime.async_send("ota.url", final_command):
                            runtime.add_log(
                                "info",
                                runtime.ota.message,
                                kind="ota.status",
                            )
                            self.entry.async_create_background_task(
                                self.hass,
                                self._async_verify_ota_timeout(runtime, attempt),
                                (
                                    "tater_satellite_ota_verify_"
                                    f"{runtime.device_id}_{attempt}"
                                ),
                            )
                        else:
                            runtime.ota.fail(
                                "Unable to send the final staged OTA command"
                            )
                # A bridge reconnect is deliberately not treated as final
                # completion. The capability check above either starts stage
                # two or records an actionable failure.
            else:
                runtime.ota.note_reconnect(
                    runtime.connection_generation,
                    payload.get("firmware_version"),
                )
            if (
                ota_was_in_progress
                and not runtime.ota.in_progress
                and runtime.ota.progress == 100
            ):
                runtime.add_log(
                    "info",
                    runtime.ota.message,
                    kind="ota.status",
                )
            elif ota_was_in_progress and not runtime.ota.in_progress:
                runtime.last_error = runtime.ota.message
                runtime.add_log(
                    "error",
                    runtime.ota.message,
                    kind="ota.status",
                )
            await runtime.async_send("state", {"state": "idle"})
            await self.async_push_settings(runtime)
            await self.async_push_display_clock(runtime)
            await self.display_panels.async_refresh_runtime(runtime)
            runtime.notify()
            await self.sat_chat.async_refresh_directories()

            async for frame in websocket:
                if frame.type == WSMsgType.TEXT:
                    if len(frame.data.encode("utf-8")) > MAX_TEXT_MESSAGE_BYTES:
                        await websocket.close(code=1009)
                        break
                    try:
                        message = parse_text_message(frame.data)
                        await self._handle_text_message(runtime, message)
                    except (ValueError, json.JSONDecodeError) as err:
                        await runtime.async_send(
                            "error", {"ok": False, "error": str(err)}
                        )
                    except Exception as err:
                        _LOGGER.exception(
                            "Unable to handle message from %s",
                            runtime.device_id,
                        )
                        await runtime.async_send(
                            "error",
                            {
                                "ok": False,
                                "error": str(err) or type(err).__name__,
                            },
                        )
                elif frame.type == WSMsgType.BINARY:
                    data = bytes(frame.data or b"")
                    if await self.sat_chat.async_route_binary(runtime, data):
                        continue
                    if self.intercom.add_audio(runtime, data):
                        continue
                    if is_wake_verifier_packet(data):
                        self.entry.async_create_background_task(
                            self.hass,
                            self._async_handle_wake_verifier_packet(
                                runtime,
                                data,
                                websocket,
                            ),
                            f"tater_satellite_wake_verifier_{runtime.device_id}",
                        )
                    elif runtime.assist_entity is not None:
                        runtime.assist_entity.device_audio(data)
                elif frame.type in {
                    WSMsgType.CLOSE,
                    WSMsgType.CLOSED,
                    WSMsgType.ERROR,
                }:
                    break
        except asyncio.TimeoutError:
            with contextlib.suppress(Exception):
                await websocket.close(code=1002)
        except asyncio.CancelledError:
            raise
        except Exception as err:
            _LOGGER.exception("Tater satellite WebSocket failed")
            if runtime is not None:
                runtime.last_error = text(err) or type(err).__name__
        finally:
            if runtime is not None and runtime.websocket is websocket:
                close_code = websocket.close_code
                websocket_error = websocket.exception()
                close_detail = (
                    f"WebSocket disconnected (code {close_code or 'unknown'}"
                    f"{f': {websocket_error}' if websocket_error else ''})"
                )
                abnormal_close = close_code not in {1000, 1001}
                runtime.add_log(
                    "warning" if abnormal_close else "info",
                    close_detail,
                    kind="transport",
                )
                if abnormal_close and not self._shutting_down:
                    runtime.last_error = close_detail
                self.intercom.handle_disconnect(runtime)
                self.bluetooth.disconnect_runtime(runtime)
                if runtime.assist_entity is not None:
                    with contextlib.suppress(Exception):
                        await runtime.assist_entity.async_device_voice_stop(
                            {"abort": True}
                        )
                runtime.websocket = None
                runtime.wake_audio_assembler = None
                runtime.connected = False
                await self.sat_chat.async_handle_disconnect(runtime)
                await self.display_panels.async_handle_disconnect(runtime)
                runtime.ota.note_disconnect()
                runtime.finish_audio()
                runtime.fail_playback_waiters()
                runtime.fail_pending_requests()
                await self.media.async_handle_disconnect(runtime)
                runtime.notify()
        return websocket
