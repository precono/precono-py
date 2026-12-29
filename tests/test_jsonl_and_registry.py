"""Tests for the JSONL stream helpers and Location extension registry checks."""

import json

import pytest

from precono import (
    Diagnostic,
    Diagnostics,
    LogEvent,
    PreconoValidationError,
    canonical_json,
    validate_with_registry,
)


def diagnostic_dict(**overrides):
    base = {
        "code": "ACME_PARSE_ERROR",
        "severity": "error",
        "message": "Unexpected token at line 1",
        "source": "acme",
    }
    base.update(overrides)
    return base


def log_event_dict(**overrides):
    base = {
        "timestamp": "2026-01-02T03:04:05Z",
        "channel": "acme.compile",
        "level": "info",
        "message": "Compiled.",
    }
    base.update(overrides)
    return base


def test_diagnostics_to_jsonl_canonical_lines():
    first = Diagnostic.from_dict(diagnostic_dict())
    second = Diagnostic.from_dict(diagnostic_dict(code="ACME_SYNTAX_ERROR"))
    encoded = Diagnostics.to_jsonl([first, second])
    assert encoded.endswith("\n")
    lines = encoded.split("\n")
    assert lines[-1] == ""
    assert lines[0] == canonical_json(first.to_dict())
    assert lines[1] == canonical_json(second.to_dict())


def test_diagnostics_to_jsonl_accepts_collection_single_and_hashes():
    collection = Diagnostics.from_dict(
        {"diagnostics": [diagnostic_dict(), diagnostic_dict(code="ACME_OTHER")]}
    )
    from_collection = Diagnostics.to_jsonl(collection)
    from_hashes = Diagnostics.to_jsonl(
        [diagnostic_dict(), diagnostic_dict(code="ACME_OTHER")]
    )
    assert from_collection == from_hashes

    single = Diagnostic.from_dict(diagnostic_dict())
    assert Diagnostics.to_jsonl(single) == canonical_json(single.to_dict()) + "\n"
    assert Diagnostics.to_jsonl(diagnostic_dict()) == Diagnostics.to_jsonl(single)


def test_diagnostics_to_jsonl_empty():
    assert Diagnostics.to_jsonl([]) == ""
    assert Diagnostics.to_jsonl(Diagnostics(diagnostics=[])) == ""


def test_diagnostics_from_jsonl_ignores_blank_lines_and_applies_defaults():
    payload = "\n".join(
        [
            "",
            json.dumps(diagnostic_dict(future_flag=True)),
            "   ",
            json.dumps(dict(diagnostic_dict(), schema_version="0.1.0")),
            "",
        ]
    )
    parsed = Diagnostics.from_jsonl(payload)
    assert [item.code for item in parsed] == ["ACME_PARSE_ERROR"] * 2
    assert parsed[0].schema_version == "0.2.0"
    assert parsed[0].unmapped == {"future_flag": True}
    assert parsed[1].schema_version == "0.1.0"


def test_diagnostics_jsonl_roundtrip():
    diagnostics = [
        Diagnostic.from_dict(diagnostic_dict(location={"artifact": "a.adoc"})),
        Diagnostic.from_dict(diagnostic_dict(code="ACME_OTHER")),
    ]
    encoded = Diagnostics.to_jsonl(diagnostics)
    parsed = Diagnostics.from_jsonl(encoded)
    assert [item.to_dict() for item in parsed] == [
        item.to_dict() for item in diagnostics
    ]


def test_diagnostics_from_jsonl_rejects_invalid_lines():
    with pytest.raises(PreconoValidationError):
        Diagnostics.from_jsonl(json.dumps({"message": "missing fields"}) + "\n")
    with pytest.raises(ValueError):
        Diagnostics.from_jsonl("{not json}\n")


def test_log_event_to_jsonl_and_from_jsonl():
    first = LogEvent.from_dict(log_event_dict())
    second = LogEvent.from_dict(log_event_dict(level="warn"))
    encoded = LogEvent.to_jsonl([first, second])
    assert encoded == (
        canonical_json(first.to_dict()) + "\n" + canonical_json(second.to_dict()) + "\n"
    )
    assert LogEvent.to_jsonl(first) == canonical_json(first.to_dict()) + "\n"
    assert LogEvent.to_jsonl(log_event_dict()) == LogEvent.to_jsonl(first)
    assert LogEvent.to_jsonl([]) == ""

    payload = "\n" + encoded + json.dumps(log_event_dict(future=True)) + "\n\n"
    parsed = LogEvent.from_jsonl(payload)
    assert [event.level for event in parsed] == ["info", "warn", "info"]
    assert parsed[2].unmapped == {"future": True}
    assert parsed[0].to_dict() == first.to_dict()


def test_log_event_from_jsonl_rejects_invalid_lines():
    with pytest.raises(PreconoValidationError):
        LogEvent.from_jsonl(json.dumps({"level": "info"}) + "\n")
    with pytest.raises(ValueError):
        LogEvent.from_jsonl("not json\n")


PROFILE = {
    "profile": "example",
    "profile_version": "0.2.0",
    "schema_version": "0.2.0",
    "source": "example",
    "codes": {"EXAMPLE_NOTICE": {"source": "example", "default_severity": "info"}},
    "extensions": {
        "example.anchor": {"type": "string"},
        "example.step": {"type": "integer"},
    },
}


def registry_errors(location):
    return validate_with_registry(
        "diagnostic",
        {
            "code": "EXAMPLE_NOTICE",
            "severity": "info",
            "message": "Workflow step completed.",
            "source": "example",
            "location": location,
        },
        [PROFILE],
    )


def error_pairs(errors):
    return [(error.pointer, error.keyword) for error in errors]


def test_location_extension_declared_is_accepted():
    assert registry_errors({"artifact": "doc.adoc", "example.anchor": "_sec1"}) == []


def test_location_extension_undeclared_is_rejected():
    pairs = error_pairs(
        registry_errors({"artifact": "doc.adoc", "example.unknown": "_sec1"})
    )
    assert ("/location/example.unknown", "undeclared_extension") in pairs


def test_location_extension_wrong_type_is_rejected():
    pairs = error_pairs(registry_errors({"example.anchor": 42}))
    assert ("/location/example.anchor", "type") in pairs


def test_location_plain_fields_are_free_form():
    assert registry_errors({"artifact": "doc.adoc", "custom_field": 42}) == []
