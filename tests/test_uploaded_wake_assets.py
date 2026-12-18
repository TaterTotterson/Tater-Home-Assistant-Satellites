"""Exercise uploaded wake files over HTTP using the URLs sent to satellites."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock
from urllib.parse import urljoin, urlsplit

from aiohttp import ClientSession, web
from aiohttp.test_utils import TestServer

from test_handshake_and_wake_revision import settings
from test_http_admin import load_views
from test_wake_arbitration import load_methods


class UploadedWakeAssetTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        views = load_views()
        manager_type = load_methods(
            "manager.py", "TaterSatelliteManager",
            {"async_upload_asset", "firmware_settings", "_asset_url", "asset_file"},
            base64=base64, hashlib=hashlib, hmac=hmac, json=json, Path=Path,
            secrets=secrets, time=time, text=lambda value: str(value or "").strip(),
            _MAX_MODEL_BYTES=512 * 1024, _MAX_SOUND_BYTES=512 * 1024,
            API_BASE_PATH=views["API_BASE_PATH"], _local_utc_offset_seconds=lambda: 0,
            DEFAULT_SETTINGS=settings.DEFAULT_SETTINGS,
            DEVICE_ACTIVATION_KEYS=settings.DEVICE_ACTIVATION_KEYS,
            board_is_s3_screen=settings.board_is_s3_screen,
            firmware_payload=settings.firmware_payload,
        )
        manager = self.manager = manager_type()
        manager._assets_root = Path(self.enterContext(TemporaryDirectory()))
        manager.data = {"assets": {}}
        manager.async_save = AsyncMock()
        manager.hass = SimpleNamespace(async_add_executor_job=asyncio.to_thread)
        manager.media = SimpleNamespace(output_channel_mode=lambda _: "mono")
        views["_manager"] = lambda request: manager
        view = views["AssetFileView"]()

        async def download(request):
            return await view.get(request, **request.match_info)

        app = web.Application()
        for url in (view.url, *getattr(view, "extra_urls", [])):
            app.router.add_get(url, download)
        server = await self.enterAsyncContext(TestServer(app))
        self.client = await self.enterAsyncContext(ClientSession())
        self.base = str(server.make_url("/")).rstrip("/")
        manager.runtimes = {
            "sat1": SimpleNamespace(
                server_base_url=self.base, board="satellite1", capabilities={}, record={},
            )
        }
        self.model = b"\x1c\x00\x00\x00TFL3test model"
        self.sound = b"RIFF\x04\x00\x00\x00WAVE"
        self.upload = await manager.async_upload_asset(
            "wake_model", "test.tflite", "Test", base64.b64encode(self.model).decode(),
        )
        self.wav = await manager.async_upload_asset(
            "wake_sound", "test.wav", "Sound", base64.b64encode(self.sound).decode(),
        )
        manager.effective_settings = lambda _: {
            "wake_word": "custom_url", "wake_model_asset_id": self.upload["id"],
            "wake_sound": "custom", "wake_sound_asset_id": self.wav["id"],
        }
        self.payload = manager.firmware_settings("sat1")

    async def test_satellite_downloads_manifest_then_relative_model(self):
        url = self.payload["wake_word_url"]
        async with self.client.get(url) as response:
            self.assertEqual(response.status, 200)
            manifest = await response.json()
        model_url = urljoin(url, manifest["model"])
        async with self.client.get(model_url) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(await response.read(), self.model)
        self.assertEqual(self.payload["wake_model_revision"], hashlib.sha256(self.model).hexdigest())
        self.assertFalse(urlsplit(url).query)
        self.assertIn(self.upload["token"], urlsplit(model_url).path.split("/"))

    async def test_sound_and_legacy_signed_links(self):
        for asset, key, expected in (
            (self.upload, "wake_word_url", self.model),
            (self.wav, "wake_sound_url", self.sound),
        ):
            url = urljoin(self.payload[key], asset["filename"])
            legacy = url.replace(f"/{asset['token']}/", "/") + f"?token={asset['token']}"
            for link in (url, legacy):
                async with self.client.get(link) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(await response.read(), expected)

    async def test_token_is_required_and_bound_to_one_upload(self):
        token = self.upload["token"]
        url = self.payload["wake_word_url"]
        for invalid in (
            url.replace(f"/{token}/", "/"),
            url.replace(token, self.wav["token"]),
            url.replace(token, "wrong") + f"?token={token}",
            url.replace(token, "invalid-é"),
            urljoin(url, self.wav["filename"]),
        ):
            async with self.client.get(invalid) as response:
                self.assertEqual(response.status, 404)
