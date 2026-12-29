"""Schema 0.3.0 model, validation and attribute tests."""

import pytest

from precono import (
    APPLICABILITIES,
    CLASSIFICATIONS,
    SCHEMA_VERSION,
    Channel,
    Diagnostic,
    Diagnostics,
    LogEvent,
    PreconoValidationError,
    StreamEnvelope,
    parse_policy,
    validate,
)


def minimal_diagnostic(**overrides):
    base = {
        "code": "ACME_PARSE_ERROR",
        "severity": "error",
        "message": "Unexpected token",
        "source": "acme",
    }
    base.update(overrides)
    return base


def test_schema_version_constant():
    assert SCHEMA_VERSION == "0.3.0"
    assert Diagnostic.from_dict(minimal_diagnostic()).schema_version == "0.3.0"
    assert Channel.from_dict(
        {"name": "acme.compile", "level": "info", "source": "acme"}
    ).schema_version == "0.3.0"
    assert LogEvent.from_dict(
        {
            "timestamp": "2026-12-29T02:00:00Z",
            "channel": "acme.compile",
            "level": "info",
        }
    ).schema_version == "0.3.0"
    assert Diagnostics.from_dict({"diagnostics": []}).schema_version == "0.3.0"


def test_classification_and_applicability_enum_constants():
    assert list(CLASSIFICATIONS) == ["public", "internal", "private", "secret"]
    assert list(APPLICABILITIES) == ["safe", "unsafe", "manual"]


def test_diagnostic_fix_is_first_class_attribute():
    fix = {
        "applicability": "safe",
        "confidence": 0.9,
        "rationale": "Replace the stray token.",
        "edits": [
            {
                "location": {
                    "artifact": "file:///work/doc.adoc",
                    "range": {
                        "start": {"line": 1, "column": 1},
                        "end": {"line": 1, "column": 4},
                    },
                },
                "replacement": "<<",
                "future_edit_field": True,
            }
        ],
        "links": ["https://www.precono.org/docs/"],
        "future_subfield": {"a": 1},
    }
    diagnostic = Diagnostic.from_dict(minimal_diagnostic(fix=fix))
    assert diagnostic.fix == fix
    assert diagnostic.unmapped == {}
    assert diagnostic.to_dict()["fix"] == fix
    assert "future_subfield" not in diagnostic.unmapped


def test_diagnostic_classification_first_class_attribute():
    diagnostic = Diagnostic.from_dict(
        minimal_diagnostic(classification="private")
    )
    assert diagnostic.classification == "private"
    assert diagnostic.unmapped == {}
    assert diagnostic.to_dict()["classification"] == "private"


def test_channel_and_log_event_classification():
    channel = Channel.from_dict(
        {
            "name": "globex.compile",
            "level": "info",
            "source": "globex",
            "classification": "internal",
        }
    )
    assert channel.classification == "internal"
    assert channel.unmapped == {}
    assert channel.to_dict()["classification"] == "internal"

    event = LogEvent.from_dict(
        {
            "timestamp": "2026-12-29T02:00:00Z",
            "channel": "globex.compile",
            "level": "info",
            "classification": "secret",
        }
    )
    assert event.classification == "secret"
    assert event.unmapped == {}
    assert event.to_dict()["classification"] == "secret"


def test_diagnostics_provenance_first_class_attribute():
    provenance = {
        "tool": {"name": "acme", "version": "1.2.3", "future_tool": 1},
        "schema_version": "0.3.0",
        "input_digest": {"algorithm": "sha256", "value": "a" * 64},
        "future_provenance_field": {"nested": True},
    }
    payload = Diagnostics.from_dict(
        {
            "diagnostics": [minimal_diagnostic()],
            "provenance": provenance,
        }
    )
    assert payload.provenance == provenance
    assert payload.unmapped == {}
    assert payload.to_dict()["provenance"] == provenance
    assert "future_provenance_field" not in payload.unmapped


def test_maximum_keyword_is_enforced():
    diagnosis = minimal_diagnostic(
        fix={"applicability": "safe", "confidence": 1.5, "edits": []}
    )
    pairs = [(error.pointer, error.keyword) for error in validate("diagnostic", diagnosis)]
    assert ("/fix/confidence", "maximum") in pairs


def test_fix_minimum_and_definite_confidence_bounds_valid():
    for confidence in (0, 1, 0.0, 1.0):
        diagnosis = minimal_diagnostic(
            fix={"applicability": "safe", "confidence": confidence, "edits": []}
        )
        assert validate("diagnostic", diagnosis) == []


def test_stream_envelope_validation_reports_message_pointer():
    envelope = {
        "schema_version": "0.3.0",
        "message": minimal_diagnostic(severity="critical"),
    }
    pairs = [
        (error.pointer, error.keyword)
        for error in validate("stream_envelope", envelope)
    ]
    assert ("/message/severity", "enum") in pairs


def test_stream_envelope_missing_code_detected_as_diagnostic():
    envelope = {
        "schema_version": "0.3.0",
        "message": {
            "schema_version": "0.3.0",
            "severity": "error",
            "message": "Unexpected token",
            "source": "acme",
        },
    }
    pairs = [
        (error.pointer, error.keyword)
        for error in validate("stream_envelope", envelope)
    ]
    assert ("/message/code", "required") in pairs


def test_stream_envelope_unmatched_message_type_error():
    envelope = {"schema_version": "0.3.0", "message": {"foo": "bar"}}
    pairs = [
        (error.pointer, error.keyword)
        for error in validate("stream_envelope", envelope)
    ]
    assert ("/message", "type") in pairs


def test_stream_envelope_model_parse_and_serialize():
    envelope = StreamEnvelope.from_dict(
        {
            "message": minimal_diagnostic(),
            "future_field": 1,
        }
    )
    assert envelope.schema_version == "0.3.0"
    assert isinstance(envelope.message, Diagnostic)
    assert envelope.message.schema_version == "0.3.0"
    assert envelope.unmapped == {"future_field": 1}
    assert envelope.to_dict() == {
        "schema_version": "0.3.0",
        "message": minimal_diagnostic(schema_version="0.3.0"),
        "future_field": 1,
    }


def test_stream_envelope_message_types():
    log_event = StreamEnvelope.from_dict(
        {
            "message": {
                "timestamp": "2026-12-29T02:00:00Z",
                "channel": "acme.compile",
                "level": "info",
            }
        }
    )
    assert isinstance(log_event.message, LogEvent)
    channel = StreamEnvelope.from_dict(
        {
            "message": {
                "name": "acme.compile",
                "level": "info",
                "source": "acme",
            }
        }
    )
    assert isinstance(channel.message, Channel)
    diagnostics = StreamEnvelope.from_dict(
        {
            "message": {
                "diagnostics": [minimal_diagnostic()],
            }
        }
    )
    assert isinstance(diagnostics.message, Diagnostics)
    assert diagnostics.message.diagnostics[0].schema_version == "0.3.0"


def test_stream_envelope_message_unmapped_is_own():
    envelope = StreamEnvelope.from_dict(
        {
            "schema_version": "0.3.0",
            "message": minimal_diagnostic(future_diag_field=True),
        }
    )
    assert envelope.unmapped == {}
    assert envelope.message.unmapped == {"future_diag_field": True}
    assert envelope.to_dict()["message"]["future_diag_field"] is True


def test_parse_policy_defaults_and_errors():
    parsed = parse_policy({})
    assert parsed["schema_version"] == "0.3.0"
    with pytest.raises(PreconoValidationError) as caught:
        parse_policy({"filter": "bad=no-such-level"})
    assert any(error.pointer == "/filter" for error in caught.value.errors)
    with pytest.raises(PreconoValidationError):
        parse_policy({"unknown_field": True})
    with pytest.raises(PreconoValidationError):
        parse_policy({"routing": "acme=>not-a-sink"})
