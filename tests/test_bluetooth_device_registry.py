"""Exercise scanner registration and HA parent-device identity without HA imports."""

from __future__ import annotations

import ast
import asyncio
import contextlib
import hashlib
import logging
from pathlib import Path
import secrets
from types import MethodType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock
from uuid import uuid4


COMPONENT = Path(__file__).resolve().parents[1] / "custom_components/tater_satellite"
DOMAIN = "tater_satellite"


class DeviceRegistry:
    def __init__(self):
        self.devices = {}
        self.created = []
        self.lookups = []
        self.lookup_error = None
        self.create_error = None

    def async_get_device_by_identifier(self, identifier, entry_id):
        self.lookups.append((identifier, entry_id))
        if self.lookup_error:
            raise self.lookup_error
        device = self.devices.get(identifier)
        return device if device and device.config_entry_id == entry_id else None

    def async_get_device(self, *, identifiers):
        return next((self.devices[key] for key in identifiers if key in self.devices), None)

    def async_get_or_create(self, **metadata):
        if self.create_error:
            raise self.create_error
        existing = self.async_get_device(identifiers=metadata["identifiers"])
        if existing:
            return existing
        self.created.append(metadata)
        device = SimpleNamespace(id=uuid4().hex, area_id=None, name_by_user=None, **metadata)
        for identifier in metadata["identifiers"]:
            self.devices[identifier] = device
        return device

    def add_satellite(self, runtime):
        return self.async_get_or_create(
            config_entry_id="bridge-entry", identifiers={(DOMAIN, runtime.device_id)},
            name=runtime.name,
        )


def load_proxy(registry, register):
    """Run the production proxy class and the manager's real registry lookup."""
    path = COMPONENT / "bluetooth_proxy.py"
    tree = ast.parse(path.read_text())
    nodes = [node for node in tree.body if isinstance(node, (ast.ClassDef, ast.FunctionDef))
             and node.name in {"normalize_address", "scanner_source", "TaterBluetoothProxyManager"}]
    manager_tree = ast.parse((COMPONENT / "manager.py").read_text())
    manager = next(node for node in manager_tree.body
                   if isinstance(node, ast.ClassDef) and node.name == "TaterSatelliteManager")
    lookup = next(node for node in manager.body
                  if isinstance(node, ast.FunctionDef) and node.name == "_registry_device")
    namespace = dict(
        asyncio=asyncio, contextlib=contextlib, hashlib=hashlib, secrets=secrets,
        DOMAIN=DOMAIN, dr=SimpleNamespace(async_get=lambda _hass: registry),
        bluetooth=SimpleNamespace(async_register_scanner=register),
        _LOGGER=logging.getLogger(__name__),
    )
    module = ast.Module(body=[ast.ImportFrom(
        module="__future__", names=[ast.alias(name="annotations")], level=0
    ), lookup, *nodes], type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), str(path), "exec"), namespace)

    class Scanner:
        def __init__(self, proxy, runtime):
            self.runtime = runtime
            self.source = namespace["scanner_source"](runtime)
            self.cancel = Mock()

        def async_setup(self):
            return self.cancel

    namespace["TaterBluetoothScanner"] = Scanner
    return namespace["TaterBluetoothProxyManager"], namespace["_registry_device"]


class BluetoothDeviceRegistryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.registry = DeviceRegistry()
        self.register = Mock(side_effect=lambda *args, **kwargs: Mock())
        proxy_class, lookup = load_proxy(self.registry, self.register)
        self.tasks = []

        def background_task(_hass, coroutine, _name):
            task = asyncio.create_task(coroutine)
            self.tasks.append(task)
            return task

        self.manager = SimpleNamespace(
            hass=object(), entry=SimpleNamespace(
                entry_id="bridge-entry", async_create_background_task=background_task
            ),
        )
        self.manager._registry_device = MethodType(lookup, self.manager)
        self.proxy = proxy_class(self.manager)

    async def asyncTearDown(self):
        await asyncio.gather(*self.tasks)

    def runtime(self, index=1, **metadata):
        values = dict(
            device_id=f"satellite-{index}", name=f"Satellite {index}", board="radar",
            firmware_version="v5.0.8", room="Kitchen", connected=True,
            record={"hardware_id": f"02:00:00:00:00:{index:02X}"},
            capabilities={"ble_gatt": True}, async_send=AsyncMock(),
        )
        values.update(metadata)
        return SimpleNamespace(**values)

    async def test_six_satellites_share_entry_but_use_distinct_ha_device_ids(self):
        ids = []
        for index, board in enumerate(["radar"] * 4 + ["crown", "voice-pe"], start=1):
            runtime = self.runtime(index, board=board)
            device = self.registry.add_satellite(runtime)
            ids.append(device.id)
            self.proxy.async_connect_runtime(runtime)
            call = self.register.call_args
            self.assertEqual(call.kwargs["source_device_id"], device.id)
            self.assertNotEqual(call.kwargs["source_device_id"], runtime.device_id)
            self.assertEqual(call.kwargs["source_config_entry_id"], "bridge-entry")
            self.assertEqual(call.args[1].source, f"02:00:00:00:00:{index:02X}")
        self.assertEqual(len(set(ids)), 6)
        self.assertEqual(len(self.proxy._scanners), 6)

    async def test_first_connection_creates_canonical_parent_before_registration(self):
        runtime = self.runtime()
        self.proxy.async_connect_runtime(runtime)
        device = self.registry.devices[(DOMAIN, runtime.device_id)]
        self.assertEqual(self.register.call_args.kwargs["source_device_id"], device.id)
        metadata = self.registry.created[0]
        self.assertEqual(metadata["identifiers"], {(DOMAIN, runtime.device_id)})
        self.assertEqual(metadata["suggested_area"], "Kitchen")
        self.assertEqual(metadata["sw_version"], "v5.0.8")
        # Entity registration uses this same identifier and must reuse the device.
        self.assertIs(self.registry.add_satellite(runtime), device)
        self.assertEqual(len(self.registry.created), 1)
        await asyncio.gather(*self.tasks)
        self.assertEqual(runtime.async_send.await_args.args[0], "ble.gatt")
        self.assertEqual(runtime.async_send.await_args.args[1]["t"], "slots")

    async def test_existing_parent_keeps_user_name_and_area(self):
        runtime = self.runtime()
        device = self.registry.add_satellite(runtime)
        device.name_by_user = "My kitchen satellite"
        device.area_id = "user-selected-area"
        self.registry.created.clear()
        self.proxy.async_connect_runtime(runtime)
        self.assertEqual(device.name_by_user, "My kitchen satellite")
        self.assertEqual(device.area_id, "user-selected-area")
        self.assertFalse(self.registry.created)

    async def test_reconnect_reuses_parent_and_cleans_up_old_scanner(self):
        runtime = self.runtime()
        self.proxy.async_connect_runtime(runtime)
        old = self.register.call_args.args[1]
        old_unregister = self.proxy._scanner_cancels[old.source][1]
        parent_id = self.register.call_args.kwargs["source_device_id"]
        self.proxy.async_connect_runtime(runtime)
        self.assertEqual(self.register.call_args.kwargs["source_device_id"], parent_id)
        self.assertEqual(self.register.call_args.args[1].source, old.source)
        self.assertEqual(len(self.proxy._scanners), 1)
        self.assertEqual(len(self.registry.created), 1)
        old.cancel.assert_called_once_with()
        old_unregister.assert_called_once_with()

    async def test_reconnect_resolves_replaced_registry_device(self):
        runtime = self.runtime()
        self.proxy.async_connect_runtime(runtime)
        old_id = self.register.call_args.kwargs["source_device_id"]
        del self.registry.devices[(DOMAIN, runtime.device_id)]
        replacement = self.registry.add_satellite(runtime)
        self.proxy.async_connect_runtime(runtime)
        self.assertEqual(self.register.call_args.kwargs["source_device_id"], replacement.id)
        self.assertNotEqual(replacement.id, old_id)

    async def test_older_ha_registry_lookup_remains_supported(self):
        runtime = self.runtime()
        device = self.registry.add_satellite(runtime)
        self.registry.async_get_device_by_identifier = None
        self.proxy.async_connect_runtime(runtime)
        self.assertEqual(self.register.call_args.kwargs["source_device_id"], device.id)

    async def test_lookup_failure_does_not_block_scanner_registration(self):
        self.registry.lookup_error = RuntimeError("registry unavailable")
        with self.assertLogs(__name__, level="WARNING"):
            self.proxy.async_connect_runtime(self.runtime())
        self.assertIsNone(self.register.call_args.kwargs["source_device_id"])
        self.assertEqual(len(self.proxy._scanners), 1)
        self.assertFalse(self.registry.created)

    async def test_creation_failure_does_not_block_scanner_registration(self):
        self.registry.create_error = RuntimeError("device creation unavailable")
        with self.assertLogs(__name__, level="WARNING"):
            self.proxy.async_connect_runtime(self.runtime())
        self.assertIsNone(self.register.call_args.kwargs["source_device_id"])
        self.assertEqual(len(self.proxy._scanners), 1)

    async def test_satellite_without_bluetooth_does_not_create_registry_device(self):
        self.proxy.async_connect_runtime(self.runtime(capabilities={}))
        self.register.assert_not_called()
        self.assertFalse(self.registry.created)
        self.assertFalse(self.registry.lookups)
        self.assertFalse(self.tasks)


if __name__ == "__main__":
    unittest.main()
