"""Tests for content-addressed diagnostics, baselines, multiplicity and attestations."""

import json

import pytest

from precono import (
    Baseline,
    Diagnostic,
    Diagnostics,
    PreconoValidationError,
    attestation,
    canonical_json,
    content_key,
    escalate_multiplicity,
    filter_by_artifacts,
    profile_digest,
)


def diagnostic_dict(**overrides):
    base = {
        "schema_version": "0.3.0",
        "code": "ACME_PARSE_ERROR",
        "severity": "error",
        "message": "Bad token",
        "source": "acme",
    }
    base.update(overrides)
    return base


def test_content_key_model_matches_mapping():
    data = diagnostic_dict(location={"artifact": "file:///work/a.adoc"})
    model = Diagnostic.from_dict(data)
    assert content_key(model) == content_key(data)
    assert content_key(model, input_digest="a" * 64) == content_key(
        data, input_digest="a" * 64
    )


def test_content_key_ignores_non_identity_fields():
    first = Diagnostic.from_dict(diagnostic_dict(message="One"))
    second = Diagnostic.from_dict(diagnostic_dict(message="Two", severity="hint"))
    assert content_key(first) == content_key(second)


def test_filter_by_artifacts_returns_models():
    values = [
        Diagnostic.from_dict(
            diagnostic_dict(location={"artifact": "file:///work/a.adoc"})
        ),
        Diagnostic.from_dict(
            diagnostic_dict(location={"artifact": "file:///work/b.adoc"})
        ),
        Diagnostic.from_dict(diagnostic_dict()),
    ]
    kept = filter_by_artifacts(values, ["file:///work/a.adoc"])
    assert len(kept) == 1
    assert isinstance(kept[0], Diagnostic)
    assert kept[0].location.artifact == "file:///work/a.adoc"
    assert filter_by_artifacts(values, []) == []


def test_filter_by_artifacts_accepts_diagnostics_payload():
    payload = Diagnostics.from_dict(
        {
            "diagnostics": [
                diagnostic_dict(location={"artifact": "file:///work/a.adoc"}),
                diagnostic_dict(location={"artifact": "file:///work/b.adoc"}),
            ]
        }
    )
    kept = filter_by_artifacts(payload, ["file:///work/b.adoc"])
    assert [item.location.artifact for item in kept] == ["file:///work/b.adoc"]


def test_baseline_json_roundtrip_and_defaults():
    baseline = Baseline(keys={"a" * 64: 2})
    assert baseline.schema_version == "0.3.0"
    parsed = Baseline.from_json(baseline.to_json())
    assert parsed == baseline
    empty = Baseline.from_json('{"schema_version": "0.3.0", "keys": {}}')
    assert empty.keys == {}
    assert empty.to_dict() == {"schema_version": "0.3.0", "keys": {}}
    with pytest.raises(PreconoValidationError):
        Baseline.from_dict({"keys": "nope"})
    with pytest.raises(ValueError):
        Baseline.from_json("[]")


def test_baseline_diff_new_resolved_unchanged_and_counts():
    first = Diagnostic.from_dict(diagnostic_dict())
    second = Diagnostic.from_dict(diagnostic_dict(code="ACME_NOTICE"))
    first_key = content_key(first)
    second_key = content_key(second)
    baseline = Baseline(keys={first_key: 1, "f" * 64: 3})
    diff = baseline.diff([first, first, second])
    assert diff["new"] == [second_key]
    assert diff["unchanged"] == [first_key]
    assert diff["resolved"] == ["f" * 64]
    assert diff["counts"] == {first_key: 2, second_key: 1}


def test_baseline_update_replaces_keys_with_run_counts():
    first = Diagnostic.from_dict(diagnostic_dict())
    second = Diagnostic.from_dict(diagnostic_dict(code="ACME_NOTICE"))
    baseline = Baseline(keys={"f" * 64: 9})
    updated = baseline.update([first, first, second])
    assert updated.keys == {content_key(first): 2, content_key(second): 1}
    assert updated.schema_version == "0.3.0"
    assert updated.to_dict()["keys"] == updated.keys


def test_escalate_multiplicity_steps_and_cap():
    items = [
        Diagnostic.from_dict(diagnostic_dict(severity="info")),
        Diagnostic.from_dict(diagnostic_dict(severity="info")),
        Diagnostic.from_dict(diagnostic_dict(severity="info")),
        Diagnostic.from_dict(diagnostic_dict(severity="info")),
        Diagnostic.from_dict(
            diagnostic_dict(code="ACME_NOTICE", severity="hint")
        ),
    ]
    escalated = escalate_multiplicity(items)
    # Count 4 -> +3 steps from info is capped at error for every occurrence.
    assert [item.severity for item in escalated[:4]] == ["error"] * 4
    assert escalated[4].severity == "hint"
    # Original models are frozen and unchanged.
    assert items[0].severity == "info"
    # Count 2 escalates one step.
    pair = [
        Diagnostic.from_dict(diagnostic_dict(severity="hint")),
        Diagnostic.from_dict(diagnostic_dict(severity="hint")),
    ]
    assert [item.severity for item in escalate_multiplicity(pair)] == [
        "info",
        "info",
    ]


def test_attestation_with_model_and_mapping():
    payload = {
        "schema_version": "0.3.0",
        "diagnostics": [diagnostic_dict()],
    }
    tool = {"name": "acme", "version": "1.2.3"}
    digest = "0123456789abcdef" * 4
    statement = attestation(payload, tool, digest)
    assert statement["_type"] == "https://in-toto.io/Statement/v1"
    assert statement["predicateType"] == "https://precono.org/attestation/v1"
    assert statement["subject"][0]["name"] == "precono-diagnostics"
    assert statement["predicate"]["diagnostic_count"] == 1
    assert statement["predicate"]["input_digest"] == {
        "algorithm": "sha256",
        "value": digest,
    }
    assert statement["predicate"]["tool"] == tool
    model = Diagnostics.from_dict(payload)
    assert attestation(model, tool, digest) == statement


def test_profile_digest_ignores_signature():
    profile = {
        "profile": "digest",
        "profile_version": "0.3.0",
        "schema_version": "0.3.0",
        "source": "digest",
    }
    signed = dict(
        profile,
        signature={"algorithm": "ed25519", "keyid": "k", "value": "c2ln"},
    )
    assert profile_digest(profile) == profile_digest(signed)
    assert len(profile_digest(profile)) == 64
    assert profile_digest(profile) == profile_digest(dict(profile))
