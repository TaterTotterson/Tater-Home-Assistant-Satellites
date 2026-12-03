"""Bounded audio-format conversion for Mini-Tater speech clips."""
from __future__ import annotations

import asyncio
import contextlib
import io
import wave
from typing import Any

TTS_CONTENT_TYPES = {"wav": "audio/wav", "mp3": "audio/mpeg"}
MAX_TTS_AUDIO_BYTES = 32 * 1024 * 1024
TTS_CONVERSION_TIMEOUT = 30


def normalize_tts_format(value: Any) -> str:
    """Keep old configurations on WAV."""
    value = str(value or "").strip().lower()
    return value if value in TTS_CONTENT_TYPES else "wav"


def tts_audio_format(audio: bytes, content_type: str) -> str:
    """Prefer the actual container over a provider's Content-Type header."""
    if audio[:4] in (b"RIFF", b"RF64") and audio[8:12] == b"WAVE":
        return "wav"
    if audio.startswith(b"ID3") or (
        len(audio) >= 2 and audio[0] == 0xFF
        and audio[1] & 0xE0 == 0xE0 and audio[1] & 0x06 == 0x02
    ):
        return "mp3"
    if audio.startswith(b"fLaC"):
        return "flac"
    if audio.startswith(b"OggS"):
        return "ogg"
    mime = content_type.partition(";")[0].strip().lower()
    return {
        "audio/wav": "wav", "audio/x-wav": "wav", "audio/wave": "wav",
        "audio/mpeg": "mp3", "audio/mp3": "mp3",
    }.get(mime, "")


async def async_read_bounded(reader: Any, limit: int, label: str) -> bytes:
    """Drain a stream without allowing a provider or converter to grow it unbounded."""
    chunks = []
    size = 0
    while chunk := await reader.read(64 * 1024):
        size += len(chunk)
        if size > limit:
            raise RuntimeError(f"{label} is too large")
        chunks.append(chunk)
    return b"".join(chunks)


async def async_convert_tts_audio(
    binary: str, audio: bytes, preferred_format: str,
) -> bytes:
    """Convert a complete clip without blocking HA's event loop or leaking a child."""
    if not audio or len(audio) > MAX_TTS_AUDIO_BYTES:
        raise RuntimeError("TTS conversion requires a non-empty, bounded audio clip")
    preferred_format = normalize_tts_format(preferred_format)
    # WAV is wrapped below with its real length, rather than FFmpeg's pipe-size
    # placeholder, so decoders can see the complete clip's actual size.
    encoding = (
        ["-c:a", "libmp3lame", "-b:a", "64k", "-f", "mp3"]
        if preferred_format == "mp3"
        else ["-c:a", "pcm_s16le", "-f", "s16le"]
    )
    try:
        process = await asyncio.create_subprocess_exec(
            binary, "-hide_banner", "-loglevel", "error", "-nostdin",
            "-protocol_whitelist", "pipe", "-i", "pipe:0", "-map", "0:a:0",
            "-vn", "-sn", "-dn", "-map_metadata", "-1", "-ar", "16000", "-ac", "1",
            *encoding, "pipe:1",
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as err:
        raise RuntimeError("Could not start Home Assistant FFmpeg for TTS conversion") from err

    async def feed() -> None:
        try:
            process.stdin.write(audio)
            await process.stdin.drain()
        except (BrokenPipeError, ConnectionResetError):
            pass  # Report the decoder's error rather than a closed input pipe.
        finally:
            process.stdin.close()

    tasks = [
        asyncio.create_task(feed()),
        asyncio.create_task(async_read_bounded(process.stdout, MAX_TTS_AUDIO_BYTES - 44, "Converted TTS audio")),
        asyncio.create_task(async_read_bounded(process.stderr, 64 * 1024, "TTS conversion error output")),
        asyncio.create_task(process.wait()),
    ]
    try:
        try:
            async with asyncio.timeout(TTS_CONVERSION_TIMEOUT):
                _, converted, error, returncode = await asyncio.gather(*tasks)
        except TimeoutError as err:
            raise RuntimeError("TTS audio conversion timed out") from err
        if returncode or not converted:
            detail = error.decode(errors="replace").strip()[:300]
            raise RuntimeError(f"TTS audio conversion failed: {detail or 'no audio returned'}")
    finally:
        for task in tasks:
            task.cancel()
        if process.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                process.kill()
        await asyncio.gather(*tasks, return_exceptions=True)
        # Drain remaining pipe buffers after killing a failed/cancelled child.
        # Waiting without draining can hang when StreamReader paused a full pipe.
        await process.communicate()
    if preferred_format == "wav":
        target = io.BytesIO()
        with wave.open(target, "wb") as output:
            output.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            output.writeframes(converted)
        return target.getvalue()
    return converted
