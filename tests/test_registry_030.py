"""Registry discovery, strict lifecycle validation and profile contracts."""

import json
from pathlib import Path

from precono import (
    Registry,
    describe_profile,
    profile_digest,
    validate_profile,
    validate_with_registry,
)

SUITE = Path(__file__).resolve().parents[1] / "testsuite"


def load_profiles():
    with (SUITE / "vectors" / "profiles.json").open(encoding="utf-8") as handle:
        return json.load(handle)["profiles"]


def test_registry_resolve_code_and_aliases():
    profiles = load_profiles()
    registry = Registry([profiles["lifecycle"]])
    assert registry.resolve_code("LIFECYCLE_NEW") == "LIFECYCLE_NEW"
    assert registry.resolve_code("LIFECYCLE_LEGACY") == "LIFECYCLE_NEW"
    assert registry.resolve_code("LIFECYCLE_OLD") == "LIFECYCLE_OLD"
    assert registry.resolve_code("LIFECYCLE_OTHER") is None


def test_registry_strict_validate_method():
    profiles = load_profiles()
    registry = Registry([profiles["lifecycle"]])
    unknown = {
        "code": "LIFECYCLE_OTHER",
        "severity": "warning",
        "message": "m",
        "source": "lifecycle",
    }
    assert registry.validate("diagnostic", unknown) == []
    pairs = [
        (error.pointer, error.keyword)
        for error in registry.validate("diagnostic", unknown, strict=True)
    ]
    assert ("/code", "unknown_code") in pairs


def test_registry_describe_profile_method_and_function():
    profiles = load_profiles()
    registry = Registry([profiles["metanorma"]])
    described = registry.describe_profile(profiles["metanorma"])
    assert described == describe_profile(profiles["metanorma"])
    assert described["profile"] == "metanorma"
    assert described["source"] == "metanorma"
    assert "metanorma.channel" in described["extensions"]
    assert described["codes"] == sorted(described["codes"])


def test_describe_profile_nested_channels_and_prefixes():
    profile = {
        "profile": "x",
        "schema_version": "0.3.0",
        "source": "x",
        "code_prefixes": ["X_EXTRA_"],
        "codes": {"X_B": {"source": "x", "summary": "b"}, "X_A": {"source": "x", "summary": "a"}},
        "extensions": {"x.b": {"type": "string"}, "x.a": {"type": "string"}},
        "channels": [
            {"name": "x.one", "level": "info", "source": "x"},
            {"name": "x.two", "level": "warn", "source": "x"},
        ],
    }
    described = describe_profile(profile)
    assert described == {
        "profile": "x",
        "profile_version": "0.3.0",
        "source": "x",
        "schema_version": "0.3.0",
        "codes": ["X_A", "X_B"],
        "channels": ["x.one", "x.two"],
        "extensions": ["x.a", "x.b"],
        "code_prefixes": ["X_EXTRA_"],
    }


def test_profile_with_signature_validates_and_digest_stable():
    profiles = load_profiles()
    signed = profiles["example"]
    assert validate_profile(signed) == []
    digest = profile_digest(signed)
    unsigned = {key: value for key, value in signed.items() if key != "signature"}
    assert digest == profile_digest(unsigned)


def test_strict_mode_ignores_profile_without_codes():
    profiles = load_profiles()
    value = {
        "code": "METANORMA_ANYTHING",
        "severity": "error",
        "message": "m",
        "source": "metanorma",
    }
    errors = validate_with_registry(
        "diagnostic", value, [profiles["metanorma"]], strict=True
    )
    assert errors == []
