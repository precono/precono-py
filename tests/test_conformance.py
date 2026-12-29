"""Shared cross-runtime conformance tests for the Precono Python runtime."""

import json
from pathlib import Path

import pytest

from precono import (
    LEVELS,
    SEVERITIES,
    STATUSES,
    Channel,
    Diagnostic,
    Diagnostics,
    Location,
    LogEvent,
    PreconoValidationError,
    Registry,
    SCHEMA_VERSION,
    canonical_json,
    validate,
    validate_profile,
    validate_with_registry,
)

SUITE = Path(__file__).resolve().parents[1] / "testsuite"

PARSERS = {
    "diagnostic": Diagnostic,
    "location": Location,
    "channel": Channel,
    "log_event": LogEvent,
    "diagnostics": Diagnostics,
}


def load(relative):
    with (SUITE / relative).open(encoding="utf-8") as handle:
        return json.load(handle)


def error_pairs(errors):
    return [(error.pointer, error.keyword) for error in errors]


def assert_expected(case_id, errors, expected):
    pairs = error_pairs(errors)
    for item in expected:
        assert (item["pointer"], item["keyword"]) in pairs, (case_id, pairs)
    if not expected:
        assert pairs == [], (case_id, pairs)


def test_manifest_matches_schema_version():
    manifest = load("manifest.json")
    assert manifest["schema_version"] == SCHEMA_VERSION


def test_valid_cases():
    for case in load("vectors/valid.json")["cases"]:
        assert validate(case["target"], case["input"]) == [], case["id"]
        model = PARSERS[case["target"]].from_dict(case["input"])
        assert model is not None, case["id"]


def test_invalid_cases():
    for case in load("vectors/invalid.json")["cases"]:
        errors = validate(case["target"], case["input"])
        assert errors, case["id"]
        assert_expected(case["id"], errors, case["errors"])
        with pytest.raises(PreconoValidationError):
            PARSERS[case["target"]].from_dict(case["input"])


def test_roundtrip_cases():
    for case in load("vectors/roundtrip.json")["cases"]:
        parser = PARSERS[case["target"]]
        model = parser.from_dict(case["input"])
        assert model.to_dict() == case["output"], case["id"]
        assert json.loads(model.to_json()) == case["output"], case["id"]
        assert parser.from_dict(case["output"]).to_dict() == case["output"], case["id"]


def test_jsonld_cases():
    for case in load("vectors/jsonld.json")["cases"]:
        parser = PARSERS[case["target"]]
        model = parser.from_dict(case["input"])
        assert model.to_dict() == case["output"], case["id"]
        assert model.unmapped == {}, case["id"]
        assert parser.from_dict(case["output"]).to_dict() == case["output"], case["id"]


def test_canonical_cases():
    for case in load("vectors/canonical.json")["cases"]:
        assert canonical_json(case["input"]) == case["output"], case["id"]


def test_unmapped_cases():
    for case in load("vectors/unmapped.json")["cases"]:
        parser = PARSERS[case["target"]]
        model = parser.from_dict(case["input"])
        assert model.unmapped == case["unmapped"], case["id"]
        assert model.to_dict() == case["output"], case["id"]


def test_enum_cases():
    vocabularies = {
        "severity": list(SEVERITIES),
        "level": list(LEVELS),
        "status": list(STATUSES),
    }
    for name, entry in load("vectors/enums.json")["enums"].items():
        assert vocabularies[name] == entry["accepted"], name
        for rejected in entry["rejected"]:
            if name == "severity":
                target = "diagnostic"
                value = {
                    "code": "ACME_PARSE_ERROR",
                    "severity": rejected,
                    "message": "m",
                    "source": "acme",
                }
                pointer = "/severity"
            elif name == "status":
                target = "diagnostic"
                value = {
                    "code": "ACME_PARSE_ERROR",
                    "severity": "error",
                    "message": "m",
                    "source": "acme",
                    "status": rejected,
                }
                pointer = "/status"
            else:
                target = "channel"
                value = {
                    "name": "globex.compile",
                    "level": rejected,
                    "source": "globex",
                }
                pointer = "/level"
            assert (pointer, "enum") in error_pairs(validate(target, value)), (
                name,
                rejected,
            )


def test_profile_cases():
    doc = load("vectors/profiles.json")
    profiles = doc["profiles"]
    for case in doc["cases"]:
        if case["validate"] == "profile":
            profile = (
                profiles[case["profile"]]
                if isinstance(case["profile"], str)
                else case["profile"]
            )
            errors = validate_profile(profile)
        else:
            registered = [profiles[ref] for ref in case["profile_refs"]]
            errors = validate_with_registry(case["target"], case["input"], registered)
        assert_expected(case["id"], errors, case["errors"])


def test_registry_aggregates_profiles():
    profiles = load("vectors/profiles.json")["profiles"]
    registry = Registry([profiles["acme"], profiles["globex"]])
    assert registry.sources() == ["acme", "globex"]
    assert "ACME_PARSE_ERROR" in registry.codes()
    assert "acme.record_id" in registry.extensions()
    assert len(registry.channels()) == 2
    assert (
        registry.validate(
            "diagnostic",
            {
                "code": "ACME_PARSE_ERROR",
                "severity": "error",
                "message": "Parse failed.",
                "source": "acme",
            },
        )
        == []
    )
