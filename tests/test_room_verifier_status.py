"""Exercise on-device verifier telemetry without a running Home Assistant."""
from __future__ import annotations

import ast
from pathlib import Path
from typing import Any
import unittest


def snapshot():
    path = Path(__file__).resolve().parents[1] / "custom_components/tater_satellite/manager.py"
    tree = ast.parse(path.read_text())
    helper = next(node for node in tree.body if getattr(node, "name", "") == "_room_verifier_snapshot")
    scope = {"Any": Any}
    exec(compile(ast.Module(body=[helper], type_ignores=[]), str(path), "exec"), scope)
    return scope["_room_verifier_snapshot"]


class RoomVerifierStatusTests(unittest.TestCase):
    def setUp(self) -> None:
        self.report = snapshot()

    def test_signed_cutoff_and_device_counts(self) -> None:
        result = self.report({"room_verifier": {
            "mode": "observe", "ready": True, "observed": 8, "would_reject": 5,
            "skipped": 2, "failures": 1, "arena_bytes": 112476,
            "last_score": -2.0, "threshold": -1.628773, "last_ms": 312,
        }}, True)
        self.assertEqual(result, {
            "status": "Observe", "mode": "observe", "observed": 8, "would_accept": 3,
            "would_reject": 5, "skipped": 2, "failures": 1, "arena_bytes": 112476,
            "last_result": "Would reject", "last_score": -2.0,
            "threshold": -1.628773, "last_ms": 312,
        })

    def test_enforcing_reports_actual_decisions(self) -> None:
        for score, decision in ((-2.0, "Rejected"), (-1.0, "Accepted")):
            with self.subTest(score=score):
                result = self.report({"room_verifier": {
                    "mode": "enforce", "ready": True, "observed": 2, "would_reject": 1,
                    "last_score": score, "threshold": -1.5, "last_ms": 400,
                }}, True)
                self.assertEqual(result["status"], "Enforcing")
                self.assertEqual(result["mode"], "enforce")
                self.assertEqual(result["last_result"], decision)
                self.assertEqual(result["would_accept"], 1)
                self.assertEqual(result["would_reject"], 1)

    def test_off_preserves_counts_and_clears_active_measurements(self) -> None:
        report = {"room_verifier": {
            "mode": "off", "ready": False, "observed": 6, "would_reject": 1,
            "last_score": 1.618, "threshold": -1.162, "last_ms": 406,
        }}

        result = self.report(report, True)
        self.assertEqual(result["status"], "Off")
        self.assertEqual(result["mode"], "off")
        self.assertEqual(result["observed"], 6)
        self.assertEqual(result["would_accept"], 5)
        self.assertEqual(result["would_reject"], 1)
        self.assertIsNone(result["last_result"])
        self.assertIsNone(result["last_score"])
        self.assertIsNone(result["threshold"])
        self.assertIsNone(result["last_ms"])
        self.assertEqual(self.report(report, False)["status"], "Offline")

    def test_older_firmware_and_invalid_measurements(self) -> None:
        self.assertIsNone(self.report({"verifier": {"completed": 50}}, True))
        waiting = self.report({"room_verifier": {"ready": False, "failures": 1}}, True)
        self.assertEqual(waiting["status"], "Unavailable")
        self.assertIsNone(waiting["last_result"])
        offline = self.report({"room_verifier": {
            "ready": True, "mode": "observe", "observed": 1, "would_reject": 4,
            "last_score": float("nan"), "threshold": -1.6, "last_ms": -1,
        }}, False)
        self.assertEqual(offline["status"], "Offline")
        self.assertEqual(offline["would_reject"], 1)
        self.assertIsNone(offline["last_score"])
        self.assertIsNone(offline["last_ms"])
