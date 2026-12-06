"""Validation and runtime metadata extraction for Tater wake bundles."""

from __future__ import annotations

import hashlib
import re
from typing import Any
from urllib.parse import urljoin, urlparse, urlsplit


_SHA256 = re.compile(r"^[0-9a-f]{64}$", re.IGNORECASE)
_BOUNDARY_MODEL_FORMAT = "tflite_stream_state_internal_quant"
_BOUNDARY_QUANTIZATION = "int8"
_BOUNDARY_SAMPLE_RATE = 16_000
_MAX_BOUNDARY_MODEL_BYTES = 200 * 1024


def _text(value: Any) -> str:
    return str(value or "").strip()


def normalize_wake_json_url(value: Any) -> str:
    """Resolve a GitHub file page to the same file's raw HTTP URL."""
    parsed = urlsplit(_text(value))
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("The wake JSON URL must start with http:// or https://.")
    parts = parsed.path.split("/", 4)
    if parsed.netloc.lower() == "github.com" and len(parts) == 5 and parts[3] == "blob" and "/" in parts[4]:
        _, owner, repo, _, path = parts
        if owner and repo:
            parsed = parsed._replace(scheme="https", netloc="raw.githubusercontent.com", path=f"/{owner}/{repo}/{path}")
    return parsed._replace(fragment="").geturl()


def _number(
    value: Any,
    default: float,
    *,
    minimum: float,
    maximum: float,
) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        result = default
    return round(max(minimum, min(maximum, result)), 3)


def _integer(value: Any, default: int, *, minimum: int, maximum: int) -> int:
    try:
        result = int(float(value))
    except (TypeError, ValueError):
        result = default
    return max(minimum, min(maximum, result))


def _has_model(section: Any, suffixes: tuple[str, ...]) -> bool:
    if not isinstance(section, dict):
        return False
    direct = _text(section.get("model"))
    if direct.lower().endswith(suffixes):
        return True
    artifacts = section.get("artifacts")
    return bool(
        isinstance(artifacts, dict)
        and any(
            isinstance(row, dict)
            and _text(row.get("file") or row.get("path")).lower().endswith(suffixes)
            for row in artifacts.values()
        )
    )


def _has_verified_model(section: Any, suffixes: tuple[str, ...]) -> bool:
    if not isinstance(section, dict):
        return False
    direct = _text(section.get("model"))
    digest = _text(section.get("model_sha256"))
    try:
        size = int(section.get("model_size_bytes") or 0)
    except (TypeError, ValueError):
        size = 0
    if direct.lower().endswith(suffixes) and _SHA256.fullmatch(digest) and size > 0:
        return True
    artifacts = section.get("artifacts")
    if not isinstance(artifacts, dict):
        return False
    for row in artifacts.values():
        if not isinstance(row, dict):
            continue
        try:
            artifact_size = int(row.get("size_bytes") or 0)
        except (TypeError, ValueError):
            artifact_size = 0
        if (
            _text(row.get("file") or row.get("path")).lower().endswith(suffixes)
            and _SHA256.fullmatch(_text(row.get("sha256")))
            and artifact_size > 0
        ):
            return True
    return False


def _revision(section: Any, raw: bytes) -> str:
    if isinstance(section, dict):
        for key in ("model_sha256", "manifest_sha256", "metadata_sha256"):
            candidate = _text(section.get(key))
            if _SHA256.fullmatch(candidate):
                return candidate.lower()
    return hashlib.sha256(raw).hexdigest()


def _has_wake_verifier(section: Any, schema: int, detector_sha: str, bundle_url: str) -> bool:
    if schema != 4 or not isinstance(section, dict):
        return False
    reference = _text(section.get("model"))
    size = section.get("model_size_bytes")
    try:
        model_url = urlsplit(urljoin(bundle_url, reference))
    except ValueError:
        return False
    return bool(
        section.get("type") == "phone_path_verifier"
        and section.get("version") == 1
        and type(size) is int
        and 0 < size <= 32 * 1024
        and reference
        and model_url.scheme in {"http", "https"}
        and model_url.hostname
        and model_url.path.lower().endswith(".json")
        and _SHA256.fullmatch(_text(section.get("model_sha256")))
        and _SHA256.fullmatch(_text(section.get("acoustic_sha256")))
        and _SHA256.fullmatch(detector_sha)
        and _text(section.get("detector_sha256")).lower() == detector_sha.lower()
    )


def _wake_boundary(section: Any, schema: int) -> dict[str, Any]:
    """Validate schema-v4 endpoint metadata and return display-safe details."""
    if section is None:
        return {
            "available": False,
            "threshold": 0.0,
            "model_revision": "",
            "model_size_bytes": 0,
        }
    if not isinstance(section, dict) or schema != 4:
        raise ValueError("The wake bundle boundary model is invalid.")

    model = _text(section.get("model"))
    digest = _text(section.get("model_sha256")).lower()
    try:
        size = int(section.get("model_size_bytes") or 0)
        threshold = float(section.get("threshold") or 0.0)
        tensor_arena_size = int(section.get("tensor_arena_size") or 0)
        sample_rate = int(section.get("sample_rate") or 0)
        search_before_ms = int(section.get("search_before_ms") or 0)
        search_after_ms = int(section.get("search_after_ms") or 0)
    except (TypeError, ValueError) as err:
        raise ValueError("The wake bundle boundary model is invalid.") from err

    bare_model = (
        bool(model)
        and "/" not in model
        and "\\" not in model
        and model.lower().endswith(".tflite")
    )
    if (
        _text(section.get("type")) != "wake_word_end"
        or not bare_model
        or not _SHA256.fullmatch(digest)
        or not 0 < size <= _MAX_BOUNDARY_MODEL_BYTES
        or _text(section.get("model_format")) != _BOUNDARY_MODEL_FORMAT
        or _text(section.get("quantization")) != _BOUNDARY_QUANTIZATION
        or sample_rate != _BOUNDARY_SAMPLE_RATE
        or not 0.0 < threshold <= 1.0
        or not 64 * 1024 <= tensor_arena_size <= 256 * 1024
        or not 0 < search_before_ms <= 2_000
        or not 0 <= search_after_ms <= 500
    ):
        raise ValueError("The wake bundle boundary model is invalid.")

    return {
        "available": True,
        "threshold": round(threshold, 3),
        "model_revision": digest,
        "model_size_bytes": size,
    }


def _esphome_manifest_url(bundle_url: str, payload: dict[str, Any], micro: dict[str, Any]) -> str:
    manifest = _text(micro.get("manifest"))
    if manifest.lower().endswith(".json"):
        return urljoin(bundle_url, manifest)
    key = _text(payload.get("key"))
    if not key:
        filename = urlparse(bundle_url).path.rsplit("/", 1)[-1]
        key = filename.removesuffix(".wake-bundle.json")
    if not key:
        raise ValueError("The wake bundle does not identify its ESPHome manifest.")
    return urljoin(bundle_url, f"{key}.esphome.json")


def parse_wake_bundle(
    payload: Any,
    bundle_url: str,
    raw: bytes,
    *,
    required_engine: str = "",
    nww_architecture: str = "cnn",
) -> dict[str, Any]:
    """Validate a schema-v1/v4 bundle and return firmware profile metadata."""
    if not isinstance(payload, dict):
        raise ValueError("The Tater wake bundle must contain a JSON object.")
    schema = payload.get("schema_version")
    if schema not in {1, 2, 3, 4} or _text(payload.get("type")) != "tater_wake_word_bundle":
        raise ValueError("The URL is not a supported Tater wake bundle.")

    micro = payload.get("micro_wake_word")
    oww = payload.get("open_wake_word")
    nano = payload.get("nano_wake_word")
    strict_artifacts = schema >= 3
    has_mww = isinstance(micro, dict) and (
        _has_verified_model(micro, (".tflite",))
        if strict_artifacts
        else _has_model(micro, (".tflite",))
    )
    has_oww = (
        _has_verified_model(oww, (".onnx", ".tflite"))
        if strict_artifacts
        else _has_model(oww, (".onnx", ".tflite"))
    )

    variants = nano.get("variants") if isinstance(nano, dict) else {}
    valid_variants: dict[str, dict[str, Any]] = {}
    if isinstance(variants, dict):
        for architecture in ("cnn", "gru"):
            variant = variants.get(architecture)
            if isinstance(variant, dict) and (
                _has_verified_model(variant, (".onnx",))
                if strict_artifacts
                else _has_model(variant, (".onnx",))
            ):
                valid_variants[architecture] = variant

    architecture = _text(nww_architecture).lower()
    if architecture not in {"cnn", "gru"}:
        architecture = "cnn"
    if required_engine == "mww" and not has_mww:
        raise ValueError("The selected wake bundle does not contain a microWakeWord model.")
    if required_engine == "oww" and not has_oww:
        raise ValueError("The selected wake bundle does not contain an openWakeWord model.")
    if required_engine == "nww" and architecture not in valid_variants:
        preferred = _text(
            nano.get("default_architecture") if isinstance(nano, dict) else ""
        ).lower()
        if preferred in valid_variants:
            architecture = preferred
        elif valid_variants:
            architecture = next(iter(valid_variants))
        else:
            raise ValueError(
                "The selected wake bundle does not contain a NanoWakeWord "
                "CNN or GRU model."
            )
    if required_engine in {"oww", "nww"} and not has_mww:
        raise ValueError(
            "The selected wake bundle needs a microWakeWord model for "
            "satellites that cannot run the companion engine."
        )

    micro = micro if isinstance(micro, dict) else {}
    micro_runtime = micro.get("micro") if isinstance(micro.get("micro"), dict) else {}
    tater_runtime = (
        micro.get("tater_native")
        if isinstance(micro.get("tater_native"), dict)
        else {}
    )
    oww = oww if isinstance(oww, dict) else {}
    selected_nww = valid_variants.get(architecture, {})
    boundary = _wake_boundary(payload.get("wake_boundary"), int(schema))
    bundle_revision = hashlib.sha256(raw).hexdigest()
    # A boundary-only training run intentionally leaves detector hashes alone.
    # Schema v4 therefore uses the complete bundle revision for every engine,
    # forcing Echo firmware to refresh the matched endpoint model as well.
    wake_revision = bundle_revision if schema == 4 else _revision(micro, raw)
    oww_revision = bundle_revision if schema == 4 else _revision(oww, raw)
    nww_revision = (
        bundle_revision if schema == 4 else _revision(selected_nww or nano, raw)
    )
    manifest_url = _esphome_manifest_url(bundle_url, payload, micro) if has_mww else ""
    result: dict[str, Any] = {
        "schema_version": int(schema),
        "wake_bundle_schema_version": int(schema),
        "bundle_url": bundle_url,
        "wake_word": _text(
            payload.get("wake_word") or payload.get("label") or payload.get("key")
        ),
        "bundle_has_mww": has_mww,
        "bundle_has_oww": has_oww,
        "bundle_has_verifier": _has_wake_verifier(
            payload.get("wake_verifier"), int(schema), _text(micro.get("model_sha256")), bundle_url,
        ),
        "wake_boundary_available": bool(boundary["available"]),
        "wake_boundary_threshold": float(boundary["threshold"]),
        "wake_boundary_model_revision": _text(boundary["model_revision"]),
        "wake_boundary_model_size_bytes": int(boundary["model_size_bytes"]),
        "manifest_url": manifest_url,
        "wake_bundle_manifest_url": manifest_url,
        "wake_model_revision": wake_revision,
        "oww_model_revision": oww_revision,
        "nww_model_revision": nww_revision,
        "nww_available_architectures": ",".join(valid_variants),
        "nww_architecture": architecture,
        "wake_profile_threshold": _number(
            micro_runtime.get("probability_cutoff"),
            0.98,
            minimum=0.01,
            maximum=0.99,
        ),
        "wake_profile_sliding_window": _integer(
            micro_runtime.get("sliding_window_size"),
            5,
            minimum=1,
            maximum=10,
        ),
        "wake_profile_close_miss_threshold": _number(
            tater_runtime.get("close_miss_threshold"),
            0.81,
            minimum=0.01,
            maximum=0.99,
        ),
        "oww_profile_threshold": _number(
            oww.get("recommended_threshold"),
            0.99,
            minimum=0.01,
            maximum=1.0,
        ),
        "oww_profile_patience": _integer(
            oww.get("recommended_patience"),
            3,
            minimum=1,
            maximum=20,
        ),
        "oww_profile_confirmation_threshold": _number(
            oww.get("recommended_confirmation_threshold"),
            0.92,
            minimum=0.01,
            maximum=1.0,
        ),
        "oww_profile_confirmation_patience": _integer(
            oww.get("recommended_confirmation_patience"),
            3,
            minimum=1,
            maximum=20,
        ),
    }
    if has_mww and schema >= 4 and _text(micro.get("model")) and not _text(micro.get("manifest")):
        # Older satellites can use the embedded MWW metadata as a legacy manifest.
        result["legacy_manifest"] = {
            "type": "micro",
            "wake_word": result["wake_word"],
            "model": normalize_wake_json_url(urljoin(bundle_url, _text(micro.get("model")))),
            "version": micro.get("version", 2),
            "micro": micro_runtime,
            "tater_native": tater_runtime,
        }
    for candidate in ("cnn", "gru"):
        variant = valid_variants.get(candidate, {})
        result[f"nww_{candidate}_profile_threshold"] = _number(
            variant.get("recommended_threshold"),
            0.99,
            minimum=0.01,
            maximum=1.0,
        )
        result[f"nww_{candidate}_profile_patience"] = _integer(
            variant.get("recommended_patience"),
            3,
            minimum=1,
            maximum=20,
        )
    result["nww_profile_threshold"] = result[
        f"nww_{architecture}_profile_threshold"
    ]
    result["nww_profile_patience"] = result[
        f"nww_{architecture}_profile_patience"
    ]
    return result
