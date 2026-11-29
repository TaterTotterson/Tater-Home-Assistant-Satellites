"""Run the production catalog and download code without a Home Assistant host."""

import ast
import asyncio
import hashlib
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest

import aiohttp
from aiohttp import web

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components/tater_satellite"


def load_catalog():
    const_source = ast.parse((COMPONENT / "const.py").read_text())
    module = ModuleType("atom_ota_catalog_test")
    module.__dict__.update(HomeAssistant=object)
    const_names = {
        "BOARD_LABELS",
        "BOARD_MANIFEST_KEYS",
        "ECHO_FIRMWARE_MANIFEST_URL",
        "ECHO_FIRMWARE_RELEASE_URL",
        "FIRMWARE_DOWNLOAD_MAX_BYTES",
        "FIRMWARE_REFRESH_SECONDS",
        "LATEST_FIRMWARE_URL",
        "THIRDREALITY_FIRMWARE_RELEASE_URL",
        "THIRDREALITY_FIRMWARE_URL",
    }
    assignments = [
        ast.Assign(targets=[node.target], value=node.value)
        for node in const_source.body
        if isinstance(node, ast.AnnAssign) and node.target.id in const_names
    ]
    exec(
        compile(ast.fix_missing_locations(ast.Module(body=assignments, type_ignores=[])), "<const>", "exec"),
        module.__dict__,
    )
    source = ast.parse((COMPONENT / "firmware.py").read_text())
    source.body = [
        node
        for node in source.body
        if not (isinstance(node, ast.ImportFrom) and (node.level or (node.module or "").startswith("homeassistant")))
    ]
    sys.modules[module.__name__] = module
    exec(compile(source, str(COMPONENT / "firmware.py"), "exec"), module.__dict__)
    return module


class AtomCatalogTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_download_and_signed_manifest_use_original_esp32(self):
        module = load_catalog()
        pcm = b"atom firmware test image"

        async def image(_request):
            return web.Response(body=pcm)

        app = web.Application()
        app.router.add_get("/atom-ota.bin", image)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]

        async def executor(function, *args):
            return function(*args)

        try:
            with tempfile.TemporaryDirectory() as work:
                async with aiohttp.ClientSession() as session:
                    module.async_get_clientsession = lambda _: session
                    catalog = module.FirmwareCatalog(
                        SimpleNamespace(
                            config=SimpleNamespace(path=lambda *parts: str(Path(work).joinpath(*parts))),
                            async_add_executor_job=executor,
                        )
                    )
                    catalog._manifest = {
                        "version": "0.7.1",
                        "devices": [
                            {
                                "key": "atom_echo",
                                "board": "atom-echo",
                                "label": "M5Stack Atom Echo",
                                "chip_family": "ESP32",
                                "flash_size": "4MB",
                                "firmware_version": "native-atom-echo-0.7.1",
                                "_source_url": f"http://127.0.0.1:{port}/manifest.json",
                                "artifacts": {
                                    "ota": {
                                        "path": "atom-ota.bin",
                                        "size_bytes": len(pcm),
                                        "sha256": hashlib.sha256(pcm).hexdigest(),
                                    }
                                },
                            }
                        ],
                    }

                    async def refresh():
                        return catalog.snapshot()

                    catalog.async_refresh = refresh
                    for alias in ("atom-echo", "atom_echo", "m5stack-atom-echo", "m5stack_atom_echo", "atomecho"):
                        self.assertEqual(module.board_manifest_key(alias), "atom_echo")
                        self.assertTrue(catalog.info_for_board(alias)["has_ota"])
                        self.assertEqual(catalog.ota_plan_for_board(alias)["initial_kind"], "ota")
                    manifest, artifact = await catalog.async_web_install_manifest(
                        "atom-echo", "http://bridge.test", "ota"
                    )
                    self.assertEqual(artifact.path.read_bytes(), pcm)
                    self.assertEqual(manifest["builds"][0]["chipFamily"], "ESP32")
                    self.assertEqual([p["offset"] for p in manifest["builds"][0]["parts"]], [0x10000, 0x1D0000])
                    self.assertFalse(manifest["new_install_prompt_erase"])
                    catalog._manifest["devices"][0]["artifacts"]["ota"]["sha256"] = "0" * 64
                    with self.assertRaisesRegex(ValueError, "SHA-256"):
                        await catalog.async_prepare("atom_echo", "ota")
                    for board in ("atom-echos3r", "atom-echo-s3r"):
                        self.assertFalse(catalog.info_for_board(board)["has_ota"])

        finally:
            await runner.cleanup()

    async def test_atom_usb_image_bound_does_not_accept_s3_sized_image(self):
        module = load_catalog()
        self.assertEqual(module.usb_app_partition_size("4MB"), 0x1C0000)
        self.assertEqual(module.usb_app_partition_size("8MB"), 0x300000)
        self.assertEqual(module.usb_app_partition_size("16MB"), 0x300000)
        self.assertEqual(module.usb_app_partition_offsets("4MB"), (0x10000, 0x1D0000))


if __name__ == "__main__":
    unittest.main()
