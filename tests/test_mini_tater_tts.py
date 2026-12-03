"""Mini-Tater TTS provider negotiation and real audio conversion."""
from __future__ import annotations

import asyncio
import importlib
import io
import shutil
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch
import wave

from test_tater_assistant import tater, _Manager
from test_tts_format import settings


audio_tools = importlib.import_module(f"{tater.__package__}.tts_audio")
WAV = tater.pcm_to_wav(b"\0\0" * 1600, {"rate": 16000, "width": 2, "channels": 1})
MP3 = b"ID3provider-mp3"


class Reader:
    def __init__(self, data):
        self.data = io.BytesIO(data)

    async def read(self, count):
        return self.data.read(count)


class Response:
    def __init__(self, data=WAV, mime="audio/wav", status=200, error=""):
        self.content = Reader(data)
        self.headers = {"Content-Type": mime}
        self.status = status
        self.error = error

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def json(self):
        return {"error": {"message": self.error}}


class MiniTaterTtsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.manager = _Manager()
        self.manager.data["global_settings"] = {}
        self.overrides = {}
        self.manager.effective_settings = lambda device_id: settings.merged_settings(
            self.manager.data["global_settings"], self.overrides.get(device_id, {}),
        )
        self.runtime = tater.MiniTaterRuntime(self.manager)
        self.converter = AsyncMock(return_value=MP3)
        self.convert_patch = patch.object(tater, "async_convert_tts_audio", self.converter)
        self.convert_patch.start()
        self.addCleanup(self.convert_patch.stop)
        self.ffmpeg = Mock(return_value=SimpleNamespace(binary="ha-ffmpeg"))
        self.modules_patch = patch.dict(sys.modules, {
            "homeassistant.components.ffmpeg": SimpleNamespace(get_ffmpeg_manager=self.ffmpeg),
        })
        self.modules_patch.start()
        self.addCleanup(self.modules_patch.stop)

    def responses(self, *responses):
        self.post = Mock(side_effect=responses)
        self.runtime._session = lambda: SimpleNamespace(post=self.post)

    def formats_requested(self):
        return [call.kwargs["json"]["response_format"] for call in self.post.call_args_list]

    async def test_default_wav_is_passed_through_without_conversion(self):
        self.responses(Response())
        self.assertEqual(await self.runtime.async_synthesize("Hello"), ("audio/wav", WAV))
        self.assertEqual(self.formats_requested(), ["wav"])
        self.converter.assert_not_awaited()
        self.ffmpeg.assert_not_called()

    async def test_native_mp3_is_requested_and_keeps_correct_mime_without_conversion(self):
        self.manager.data["global_settings"]["tts_preferred_format"] = "mp3"
        self.responses(Response(MP3, "audio/mpeg"))
        self.assertEqual(await self.runtime.async_synthesize("Hello"), ("audio/mpeg", MP3))
        self.assertEqual(self.formats_requested(), ["mp3"])
        self.converter.assert_not_awaited()

    async def test_live_global_and_device_choices_match_ha_mode(self):
        self.manager.data["global_settings"]["tts_preferred_format"] = "mp3"
        self.overrides["wav-device"] = {"tts_preferred_format_mode": "wav"}
        self.responses(Response(MP3, "audio/mpeg"), Response(), Response())
        await self.runtime.async_synthesize("First", device_id="inherited")
        await self.runtime.async_synthesize("Second", device_id="wav-device")
        self.manager.data["global_settings"]["tts_preferred_format"] = "wav"
        await self.runtime.async_synthesize("Third", device_id="inherited")
        self.assertEqual(self.formats_requested(), ["mp3", "wav", "wav"])
        self.converter.assert_not_awaited()

    async def test_server_ignoring_mp3_is_converted_even_if_its_mime_is_wrong(self):
        self.manager.data["global_settings"]["tts_preferred_format"] = "mp3"
        self.responses(Response(WAV, "audio/mpeg"))
        self.assertEqual(await self.runtime.async_synthesize("Hello"), ("audio/mpeg", MP3))
        self.converter.assert_awaited_once_with("ha-ffmpeg", WAV, "mp3")

    async def test_format_rejection_retries_wav_then_converts(self):
        self.manager.data["global_settings"]["tts_preferred_format"] = "mp3"
        self.responses(Response(status=422, error="Unsupported response_format mp3"), Response())
        self.assertEqual(await self.runtime.async_synthesize("Hello"), ("audio/mpeg", MP3))
        self.assertEqual(self.formats_requested(), ["mp3", "wav"])
        self.converter.assert_awaited_once()

    async def test_other_provider_errors_are_not_retried_as_format_errors(self):
        self.manager.data["global_settings"]["tts_preferred_format"] = "mp3"
        for status, detail in ((400, "Invalid voice"), (401, "Authentication required"), (429, "Rate limited"), (500, "Server error")):
            with self.subTest(status=status):
                self.responses(Response(status=status, error=detail))
                with self.assertRaisesRegex(RuntimeError, f"HTTP {status}"):
                    await self.runtime.async_synthesize("Hello")
                self.assertEqual(self.formats_requested(), ["mp3"])
        self.converter.assert_not_awaited()

    async def test_fastapi_format_validation_retries_wav(self):
        self.manager.data["global_settings"]["tts_preferred_format"] = "mp3"
        response = Response(status=422)
        response.json = AsyncMock(return_value={"detail": [
            {"loc": ["body", "response_format"], "msg": "Input should be 'wav'"},
        ]})
        self.responses(response, Response())
        self.assertEqual(await self.runtime.async_synthesize("Hello"), ("audio/mpeg", MP3))
        self.assertEqual(self.formats_requested(), ["mp3", "wav"])

    async def test_provider_audio_is_bounded_before_conversion(self):
        self.responses(Response(b"too large"))
        with patch.object(tater, "MAX_TTS_AUDIO_BYTES", 4):
            with self.assertRaisesRegex(RuntimeError, "too large"):
                await self.runtime.async_synthesize("Hello")
        self.converter.assert_not_awaited()

    async def test_wyoming_defaults_to_unchanged_wav_and_converts_when_mp3_is_selected(self):
        self.manager.data["tater_settings"]["tts_provider"] = "wyoming"
        self.runtime._synthesize_wyoming = AsyncMock(return_value=("audio/wav", WAV))
        self.assertEqual(await self.runtime.async_synthesize("Hello"), ("audio/wav", WAV))
        self.converter.assert_not_awaited()
        self.manager.data["global_settings"]["tts_preferred_format"] = "mp3"
        self.assertEqual(await self.runtime.async_synthesize("Hello"), ("audio/mpeg", MP3))
        self.converter.assert_awaited_once_with("ha-ffmpeg", WAV, "mp3")

    async def test_wyoming_pcm_metadata_survives_default_wav_wrapping(self):
        from wyoming.audio import AudioChunk, AudioStart, AudioStop

        client = SimpleNamespace(
            write_event=AsyncMock(),
            read_event=AsyncMock(side_effect=[
                AudioStart(rate=22050, width=2, channels=1).event(),
                AudioChunk(rate=22050, width=2, channels=1, audio=b"\x10\0" * 1200).event(),
                AudioStop().event(),
            ]),
        )
        connection = AsyncMock()
        connection.__aenter__.return_value = client
        self.manager.data["tater_settings"]["tts_provider"] = "wyoming"
        with patch("wyoming.client.AsyncTcpClient", return_value=connection):
            mime, data = await self.runtime.async_synthesize("Hello")
        self.assertEqual(mime, "audio/wav")
        with wave.open(io.BytesIO(data)) as output:
            self.assertEqual(output.getframerate(), 22050)
            self.assertEqual(output.getnframes(), 1200)
        self.converter.assert_not_awaited()


class FakeProcess:
    def __init__(self, *, output=b"", error=b"", returncode=0, hang=False):
        self.stdout = Reader(output)
        self.stderr = Reader(error)
        self.stdin = SimpleNamespace(write=Mock(), drain=AsyncMock(), close=Mock())
        self.returncode = returncode
        self.done = asyncio.Event()
        if not hang:
            self.done.set()
        self.killed = False

    async def wait(self):
        await self.done.wait()
        return self.returncode

    def kill(self):
        self.killed = True
        self.returncode = -9
        self.done.set()

    async def communicate(self):
        await self.wait()
        return b"", b""


class ConversionFailureTests(unittest.IsolatedAsyncioTestCase):
    async def test_decoder_failure_is_reported(self):
        process = FakeProcess(error=b"Invalid audio", returncode=1)
        with patch.object(audio_tools.asyncio, "create_subprocess_exec", AsyncMock(return_value=process)):
            with self.assertRaisesRegex(RuntimeError, "Invalid audio"):
                await audio_tools.async_convert_tts_audio("ffmpeg", WAV, "mp3")

    async def test_timeout_kills_and_reaps_the_converter(self):
        process = FakeProcess(returncode=None, hang=True)
        with patch.object(audio_tools.asyncio, "create_subprocess_exec", AsyncMock(return_value=process)), patch.object(audio_tools, "TTS_CONVERSION_TIMEOUT", 0.01):
            with self.assertRaisesRegex(RuntimeError, "timed out"):
                await audio_tools.async_convert_tts_audio("ffmpeg", WAV, "mp3")
        self.assertTrue(process.killed)

    async def test_cancelled_turn_kills_and_reaps_the_converter(self):
        process = FakeProcess(returncode=None, hang=True)
        with patch.object(audio_tools.asyncio, "create_subprocess_exec", AsyncMock(return_value=process)):
            task = asyncio.create_task(audio_tools.async_convert_tts_audio("ffmpeg", WAV, "mp3"))
            while not process.stdin.write.called:
                await asyncio.sleep(0)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertTrue(process.killed)

    async def test_excessive_converter_output_is_bounded_and_process_is_killed(self):
        process = FakeProcess(output=b"x" * 100, returncode=None, hang=True)
        with patch.object(audio_tools.asyncio, "create_subprocess_exec", AsyncMock(return_value=process)), patch.object(audio_tools, "MAX_TTS_AUDIO_BYTES", len(WAV)):
            process.stdout = Reader(b"x" * (len(WAV) + 1))
            with self.assertRaisesRegex(RuntimeError, "too large"):
                await audio_tools.async_convert_tts_audio("ffmpeg", WAV, "mp3")
        self.assertTrue(process.killed)


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg not installed")
class RealConversionTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_wav_mp3_wav_conversion_has_valid_containers_and_known_wav_length(self):
        binary = shutil.which("ffmpeg")
        mp3 = await audio_tools.async_convert_tts_audio(binary, WAV, "mp3")
        self.assertEqual(audio_tools.tts_audio_format(mp3, ""), "mp3")
        result = await audio_tools.async_convert_tts_audio(binary, mp3, "wav")
        self.assertEqual(int.from_bytes(result[4:8], "little"), len(result) - 8)
        with wave.open(io.BytesIO(result)) as output:
            self.assertEqual((output.getframerate(), output.getnchannels(), output.getsampwidth()), (16000, 1, 2))
            self.assertGreater(output.getnframes(), 0)
            self.assertEqual(len(output.readframes(output.getnframes())), output.getnframes() * 2)

    async def test_full_stdout_pipe_is_drained_on_failure_without_hanging(self):
        real_spawn = asyncio.create_subprocess_exec
        children = []

        async def spawn(*args, **kwargs):
            child = await real_spawn(sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'x' * 1000000); sys.stdout.flush()", **kwargs)
            children.append(child)
            return child

        with patch.object(audio_tools.asyncio, "create_subprocess_exec", spawn), patch.object(audio_tools, "MAX_TTS_AUDIO_BYTES", len(WAV)):
            with self.assertRaisesRegex(RuntimeError, "too large"):
                await asyncio.wait_for(audio_tools.async_convert_tts_audio("unused", WAV, "mp3"), timeout=3)
        self.assertIsNotNone(children[0].returncode)


if __name__ == "__main__":
    unittest.main()
