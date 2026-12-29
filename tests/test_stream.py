"""Stream helpers and StreamEnvelope model tests."""

import json
import re

import pytest

from precono import (
    Diagnostic,
    LogEvent,
    PreconoValidationError,
    StreamEnvelope,
    correlation_id_from_env,
    decode_stream,
    encode_stream,
    sink_from_env,
)


def diagnostic(**overrides):
    base = {
        "code": "ACME_PARSE_ERROR",
        "severity": "error",
        "message": "Unexpected token",
        "source": "acme",
    }
    base.update(overrides)
    return base


def test_encode_stream_accepts_models_and_default_timestamp():
    model = Diagnostic.from_dict(diagnostic())
    first = StreamEnvelope.from_dict(
        json.loads(encode_stream([model], start_seq=2).strip())
    )
    second = StreamEnvelope.from_dict(
        json.loads(encode_stream([model], start_seq=2).strip())
    )
    assert first.seq == 2
    assert re.match(
        r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", first.timestamp
    )
    assert first.message.to_dict() == model.to_dict()
    # Current-time timestamps are valid RFC 3339 instants.
    assert isinstance(second.timestamp, str)


def test_encode_stream_empty_returns_empty_string():
    assert encode_stream([]) == ""
    assert encode_stream([], timestamp="2026-12-29T02:00:00Z") == ""


def test_encode_decode_roundtrip_with_options():
    model = Diagnostic.from_dict(diagnostic())
    encoded = encode_stream(
        [model],
        process={"pid": 7, "runtime": "python"},
        correlation_id="corr-9",
        timestamp="2026-12-29T02:00:00Z",
    )
    assert encoded.endswith("\n")
    envelopes = decode_stream("\n" + encoded + "   \n")
    assert len(envelopes) == 1
    envelope = envelopes[0]
    assert isinstance(envelope, StreamEnvelope)
    assert isinstance(envelope.message, Diagnostic)
    assert envelope.process == {"pid": 7, "runtime": "python"}
    assert envelope.correlation_id == "corr-9"
    assert envelope.timestamp == "2026-12-29T02:00:00Z"


def test_decode_stream_accepts_log_event_envelope():
    line = json.dumps(
        {
            "message": {
                "timestamp": "2026-12-29T02:00:00Z",
                "channel": "acme.compile",
                "level": "info",
            }
        }
    )
    envelopes = decode_stream(line + "\n")
    assert isinstance(envelopes[0].message, LogEvent)
    assert envelopes[0].message.schema_version == "0.3.0"


def test_decode_stream_rejects_invalid_lines():
    with pytest.raises(PreconoValidationError):
        decode_stream(json.dumps({"message": {"foo": "bar"}}) + "\n")
    with pytest.raises(ValueError):
        decode_stream("{not json}\n")


def test_stream_envelope_json_roundtrip():
    envelope = StreamEnvelope.from_dict(
        {
            "message": diagnostic(),
            "seq": 0,
            "@context": "https://precono.org/ns/0.3/context.jsonld",
            "future": True,
        }
    )
    parsed = StreamEnvelope.from_json(envelope.to_json())
    assert parsed == envelope
    assert parsed.unmapped == {"future": True}


def test_sink_and_correlation_env_fallbacks():
    assert sink_from_env(None) == "jsonl://stdout"
    assert correlation_id_from_env(None) is None
    assert (
        correlation_id_from_env(
            {"TRACEPARENT": "01-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"}
        )
        is None
    )
    assert (
        correlation_id_from_env(
            {"TRACEPARENT": "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"}
        )
        == "4bf92f3577b34da6a3ce929d0e0e4736"
    )
    assert (
        correlation_id_from_env(
            {
                "PRECONO_CORRELATION_ID": "cid",
                "TRACEPARENT": "bad",
            }
        )
        == "cid"
    )
