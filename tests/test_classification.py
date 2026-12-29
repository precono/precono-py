"""Classification label resolution, redaction and sink restriction tests."""

import pytest

from precono import (
    REDACTED,
    SinkPolicy,
    Channel,
    Diagnostic,
    Diagnostics,
    LogEvent,
    classification_rank,
    effective_classification,
    most_restrictive_classification,
    redact_fields,
    redact_message,
    redact_value,
    resolve_classification,
    restrict_for_sink,
    restrict_sinks,
)


def diagnostic(**overrides):
    base = {
        "schema_version": "0.3.0",
        "code": "ACME_PARSE_ERROR",
        "severity": "error",
        "message": "Sensitive token value",
        "source": "acme",
    }
    base.update(overrides)
    return base


PROFILE = {
    "profile": "acme",
    "profile_version": "0.3.0",
    "schema_version": "0.3.0",
    "source": "acme",
    "extensions": {
        "acme.secret_note": {"type": "string", "classification": "secret"},
        "acme.run_id": {"type": "string", "classification": "internal"},
    },
    "channels": [
        {
            "name": "acme.compile",
            "level": "info",
            "source": "acme",
            "classification": "private",
        }
    ],
}


def test_classification_rank_and_invalid_label():
    assert [classification_rank(label) for label in ("public", "internal", "private", "secret")] == [0, 1, 2, 3]
    assert classification_rank(None) == 0
    with pytest.raises(ValueError):
        classification_rank("confidential")


def test_most_restrictive_wins():
    assert most_restrictive_classification("public", "internal", "secret", "private") == "secret"
    assert most_restrictive_classification("public", None, "internal") == "internal"
    assert most_restrictive_classification(["public", "private"]) == "private"
    assert most_restrictive_classification() is None
    assert most_restrictive_classification(None) is None
    assert resolve_classification("internal", "public") == "internal"


def test_redact_value_thresholds():
    assert redact_value("value", "public", "internal") == "value"
    assert redact_value("value", "internal", "internal") == "value"
    assert redact_value("value", "private", "internal") == REDACTED
    assert redact_value("value", None, "public") == "value"
    with pytest.raises(ValueError):
        redact_value("value", "secret", "bogus")


def test_redact_fields():
    record = {"public_field": "a", "secret_field": "b", "untagged": "c"}
    redacted = redact_fields(
        record,
        {"public_field": "public", "secret_field": "secret"},
        "internal",
    )
    assert redacted == {
        "public_field": "a",
        "secret_field": REDACTED,
        "untagged": "c",
    }
    assert record["secret_field"] == "b"


def test_redact_message_below_threshold_is_unchanged():
    model = Diagnostic.from_dict(
        diagnostic(classification="internal", metadata={"acme.run_id": "run-1"})
    )
    result = redact_message(model, "internal", [PROFILE])
    assert result == model
    assert result.message == "Sensitive token value"


def test_redact_message_secret_diagnostic_redacts_content():
    model = Diagnostic.from_dict(
        diagnostic(
            classification="secret",
            notes=["note one"],
            metadata={"plain": "secret-value"},
            location={
                "artifact": "file:///work/a.adoc",
                "context": "sensitive snippet",
            },
            fix={
                "applicability": "manual",
                "rationale": "sensitive rationale",
                "edits": [
                    {
                        "location": {"artifact": "file:///work/a.adoc"},
                        "replacement": "secret replacement",
                    }
                ],
            },
        )
    )
    result = redact_message(model, "internal")
    assert isinstance(result, Diagnostic)
    assert result.message == REDACTED
    assert result.notes == [REDACTED]
    assert result.metadata == {"plain": REDACTED}
    assert result.location.artifact == "file:///work/a.adoc"
    assert result.location.context == REDACTED
    assert result.fix["rationale"] == REDACTED
    assert result.fix["edits"][0]["replacement"] == REDACTED
    assert result.code == "ACME_PARSE_ERROR"
    # Original frozen model is unchanged.
    assert model.message == "Sensitive token value"


def test_redact_message_extension_classification_redacts_only_above_max():
    model = Diagnostic.from_dict(
        diagnostic(
            classification="public",
            metadata={
                "acme.secret_note": "top secret",
                "acme.run_id": "run-1",
            },
            location={
                "artifact": "file:///work/a.adoc",
                "acme.secret_note": "secret location value",
            },
        )
    )
    result = redact_message(model, "internal", PROFILE)
    assert result.message == "Sensitive token value"
    assert result.metadata == {
        "acme.secret_note": REDACTED,
        "acme.run_id": "run-1",
    }
    assert result.location.unmapped["acme.secret_note"] == REDACTED
    assert result.unmapped == {}


def test_redact_message_log_event_and_channel():
    event = LogEvent.from_dict(
        {
            "timestamp": "2026-12-29T02:00:00Z",
            "channel": "acme.compile",
            "level": "info",
            "message": "secret event",
            "classification": "secret",
            "attributes": {"acme.run_id": "run-1"},
        }
    )
    redacted_event = redact_message(event, "internal", PROFILE)
    assert isinstance(redacted_event, LogEvent)
    assert redacted_event.message == REDACTED
    assert redacted_event.attributes == {"acme.run_id": REDACTED}

    channel = Channel.from_dict(
        {
            "name": "acme.compile",
            "level": "info",
            "source": "acme",
            "description": "internal channel",
            "classification": "private",
        }
    )
    redacted_channel = redact_message(channel, "internal")
    assert isinstance(redacted_channel, Channel)
    assert redacted_channel.description == REDACTED
    assert redacted_channel.name == "acme.compile"


def test_redact_message_diagnostics_payload_and_mapping():
    payload = Diagnostics.from_dict(
        {
            "diagnostics": [
                diagnostic(classification="secret"),
                diagnostic(classification="public", message="Public message"),
            ]
        }
    )
    redacted = redact_message(payload, "internal")
    assert isinstance(redacted, Diagnostics)
    assert redacted.diagnostics[0].message == REDACTED
    assert redacted.diagnostics[1].message == "Public message"

    mapping_result = redact_message(
        diagnostic(
            classification="secret",
            metadata={"acme.secret_note": "x"},
        ),
        "internal",
        PROFILE,
    )
    assert mapping_result["message"] == REDACTED
    assert mapping_result["metadata"] == {"acme.secret_note": REDACTED}
    assert "classification" in mapping_result


def test_effective_classification_combines_labels_and_profiles():
    assert effective_classification(diagnostic()) == "public"
    assert (
        effective_classification(
            diagnostic(
                classification="internal",
                metadata={"acme.secret_note": "x"},
            ),
            PROFILE,
        )
        == "secret"
    )
    event = {
        "timestamp": "2026-12-29T02:00:00Z",
        "channel": "acme.compile",
        "level": "info",
    }
    assert effective_classification(event, PROFILE) == "private"
    assert (
        effective_classification(event, [PROFILE],)
        == "private"
    )


def test_restrict_for_sink_and_restrict_sinks():
    secret = diagnostic(classification="secret")
    internal = diagnostic(classification="internal")
    assert (
        restrict_for_sink(secret, "internal")["message"] == REDACTED
    )
    assert restrict_for_sink(internal, "internal")["message"] != REDACTED

    sink_limits = {"jsonl://stdout": "public", "secure://vault": "secret"}
    assert restrict_sinks(
        ["jsonl://stdout", "secure://vault"], secret, sink_limits
    ) == ["secure://vault"]
    assert restrict_sinks(
        ["jsonl://stdout", "secure://vault"], internal, sink_limits
    ) == ["secure://vault"]


def test_sink_policy_allows_and_restrict():
    policy = SinkPolicy(max_classification="internal")
    assert policy.allows(diagnostic(classification="internal")) is True
    assert policy.allows(diagnostic(classification="private")) is False
    restricted = policy.restrict(diagnostic(classification="secret"))
    assert restricted["message"] == REDACTED
