"""Route spoken replies to a selected Home Assistant media player."""
from __future__ import annotations

import asyncio
from contextlib import aclosing
import io
import re
import wave
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

from .tts_audio import MAX_TTS_AUDIO_BYTES, TTS_CONTENT_TYPES, async_read_bounded, tts_audio_format

LOCAL_REPLY = "device"
PLAY_MEDIA = 512
ANNOUNCE = 1048576
REPLY_TIMEOUT = 300
START_TIMEOUT = 15
END_MARGIN = 2.0
_ENTITY_ID = re.compile(r"media_player\.[a-z0-9_]+")
_UNAVAILABLE = {"unknown", "unavailable"}


def normalize_reply_target(value: Any) -> str:
    """Keep legacy configurations on the satellite's speaker."""
    token = str(value or "").strip()
    return token if token == LOCAL_REPLY or _ENTITY_ID.fullmatch(token) else LOCAL_REPLY


@dataclass(eq=False)
class ExternalReply:
    """Own one response so a cancelled or superseded turn cannot reopen the mic."""

    candidate: Any
    target: str
    url: str
    intent: dict[str, Any]
    run_ended: asyncio.Event = field(default_factory=asyncio.Event)
    task: asyncio.Task | None = None


def followup_marker() -> bytes:
    """Use the existing firmware playback-finished path to reopen the original mic."""
    output = io.BytesIO()
    with wave.open(output, "wb") as clip:
        clip.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        clip.writeframes(b"\0\0" * 2560)  # 160 ms of silence
    return output.getvalue()


def prepare_audio(content_type: str, audio: bytes) -> tuple[str, bytes, float]:
    """Measure a complete reply and give WAV players a real, seekable length."""
    if not audio or len(audio) > MAX_TTS_AUDIO_BYTES:
        raise RuntimeError("Reply audio is empty or too large")
    audio_format = tts_audio_format(audio, content_type)
    if audio_format == "wav":
        try:
            with wave.open(io.BytesIO(audio), "rb") as source:
                channels, width, rate = source.getnchannels(), source.getsampwidth(), source.getframerate()
                pcm = source.readframes(len(audio))
            if not pcm or not rate or not channels or not width:
                raise ValueError("Empty WAV audio")
            duration = len(pcm) / (rate * channels * width)
            output = io.BytesIO()
            with wave.open(output, "wb") as target:
                target.setparams((channels, width, rate, 0, "NONE", "not compressed"))
                target.writeframes(pcm)
            audio = output.getvalue()
        except (EOFError, ValueError, wave.Error) as err:
            raise RuntimeError("The reply contains invalid WAV audio") from err
    elif audio_format == "mp3":
        from mutagen.mp3 import MP3

        try:
            duration = MP3(io.BytesIO(audio)).info.length
        except Exception as err:
            raise RuntimeError("The reply contains invalid MP3 audio") from err
    else:
        raise RuntimeError("External reply playback requires WAV or MP3 audio")
    if not 0 < duration < REPLY_TIMEOUT - START_TIMEOUT:
        raise RuntimeError("The reply audio duration is unsupported or too long")
    return TTS_CONTENT_TYPES[audio_format], audio, duration


class ReplyPlayback:
    """Share player locks across satellites; keep no background tasks of our own."""

    def __init__(self, manager: Any) -> None:
        self.manager = manager
        self.hass = manager.hass
        self._locks: dict[str, asyncio.Lock] = {}

    def target_for(self, runtime: Any) -> str:
        target = normalize_reply_target(runtime.effective_settings().get("reply_playback_target"))
        # Selecting this satellite's own HA player is equivalent to its speaker.
        if self.manager.media.target_from_entity_id(target) == runtime.device_id:
            return LOCAL_REPLY
        return target

    def options(self) -> list[dict[str, str]]:
        """Offer HA players, retaining offline/deleted saved choices explicitly."""
        players = {
            state.entity_id: state
            for state in self.hass.states.async_all("media_player")
            if int(state.attributes.get("supported_features") or 0) & PLAY_MEDIA
        }
        saved = {
            normalize_reply_target((runtime.record.get("overrides") or {}).get("reply_playback_target"))
            for runtime in self.manager.runtimes.values()
        } - {LOCAL_REPLY}
        options = []
        for entity_id in players.keys() | saved:
            state = players.get(entity_id)
            name = str(state.attributes.get("friendly_name") or entity_id) if state else entity_id
            suffix = " (unavailable)" if state is None or state.state in _UNAVAILABLE else ""
            options.append({"value": entity_id, "label": name + suffix})
        options.sort(key=lambda option: (option["label"].casefold(), option["value"]))
        return [{"value": LOCAL_REPLY, "label": "This satellite"}, *options]

    def validate_target(self, value: Any) -> str:
        target = normalize_reply_target(value)
        if str(value or "").strip() not in ("", LOCAL_REPLY) and target == LOCAL_REPLY:
            raise ValueError("Choose This satellite or a Home Assistant media player")
        if target != LOCAL_REPLY:
            self._player(target, require_available=False)
        return target

    def _player(self, entity_id: str, *, require_available: bool = True) -> Any:
        state = self.hass.states.get(entity_id)
        if state is None or not int(state.attributes.get("supported_features") or 0) & PLAY_MEDIA:
            raise ValueError("The reply player is missing or does not support media playback")
        if require_available and state.state in _UNAVAILABLE:
            raise RuntimeError("The selected reply player is unavailable")
        return state

    async def _audio(self, url: str) -> tuple[str, bytes, float]:
        path = urlparse(url).path
        prefix = "/api/tater/satellite/v1/tater/audio/"
        clip = self.manager.tater_assistant.clip(path.removeprefix(prefix)) if path.startswith(prefix) else None
        if clip is None and path.startswith("/api/tts_proxy/"):
            from homeassistant.components.tts import async_get_stream

            stream = async_get_stream(self.hass, path.removeprefix("/api/tts_proxy/"))
            if stream is not None:
                # Consume HA's existing TTS result directly, avoiding a loopback
                # HTTP request and dependence on the server's public TLS address.
                chunks = []
                size = 0
                async with asyncio.timeout(30):
                    async with aclosing(stream.async_stream_result()) as result:
                        async for chunk in result:
                            size += len(chunk)
                            if size > MAX_TTS_AUDIO_BYTES:
                                raise RuntimeError("Reply audio is too large")
                            chunks.append(chunk)
                clip = (stream.content_type, b"".join(chunks))
        if clip is None:
            from homeassistant.helpers.aiohttp_client import async_get_clientsession

            async with asyncio.timeout(30):
                async with async_get_clientsession(self.hass).get(url) as response:
                    response.raise_for_status()
                    data = await async_read_bounded(response.content, MAX_TTS_AUDIO_BYTES, "Reply audio")
                    clip = (response.headers.get("Content-Type", ""), data)
        return prepare_audio(*clip)

    async def async_play(self, runtime: Any, entity_id: str, url: str) -> None:
        """Play once, observing completion or using a bounded audio-duration fallback."""
        from homeassistant.core import callback
        from homeassistant.helpers.event import async_track_state_change_event

        self._player(entity_id)
        lock = self._locks.setdefault(entity_id, asyncio.Lock())
        async with asyncio.timeout(REPLY_TIMEOUT):
            async with lock:
                mime, audio, duration = await self._audio(url)
                state = self._player(entity_id)
                clip_id = self.manager.tater_assistant.store_clip(mime, audio)
                playback_url = f"{self.manager.public_base_url()}/api/tater/satellite/v1/tater/audio/{clip_id}"
                loop = asyncio.get_running_loop()
                changed = asyncio.Event()
                started_at = None
                buffering = False
                finished = False
                error = ""

                @callback
                def player_changed(event: Any) -> None:
                    nonlocal started_at, buffering, finished, error
                    new = event.data.get("new_state")
                    if new is None or new.state in _UNAVAILABLE:
                        error = "The selected reply player became unavailable"
                    else:
                        media_id = str(new.attributes.get("media_content_id") or "")
                        ours = media_id == playback_url or (media_id and clip_id in media_id)
                        old = event.data.get("old_state")
                        if new.state == "buffering" and (ours or not media_id):
                            buffering = True
                        elif new.state == "playing" and (ours or (not media_id and (old is None or old.state != "playing"))):
                            started_at = started_at or loop.time()
                            buffering = False
                        elif started_at is not None and new.state in {"idle", "off", "paused"}:
                            finished = True
                        elif started_at is not None and media_id and not ours:
                            finished = True  # A user replaced this reply with other audio.
                    changed.set()

                unsubscribe = async_track_state_change_event(self.hass, [entity_id], player_changed)
                sent_at = loop.time()
                try:
                    data = {
                        "entity_id": entity_id, "media_content_id": playback_url,
                        "media_content_type": mime,
                    }
                    if int(state.attributes.get("supported_features") or 0) & ANNOUNCE:
                        data["announce"] = True
                    await self.hass.services.async_call("media_player", "play_media", data, blocking=True)
                    accepted_at = loop.time()
                    while True:
                        if error:
                            raise RuntimeError(error)
                        if finished:
                            return
                        if started_at is not None:
                            deadline = started_at + duration + END_MARGIN
                        elif buffering:
                            deadline = sent_at + START_TIMEOUT
                        else:
                            # Announcement overlays often leave the old music's
                            # state unchanged. Wait for the full clip plus slack.
                            deadline = accepted_at + duration + END_MARGIN
                        remaining = deadline - loop.time()
                        if remaining <= 0:
                            if buffering and started_at is None:
                                raise RuntimeError("The selected reply player did not start playback")
                            return
                        changed.clear()
                        try:
                            await asyncio.wait_for(changed.wait(), timeout=remaining)
                        except TimeoutError:
                            pass
                finally:
                    unsubscribe()
