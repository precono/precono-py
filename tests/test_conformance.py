"""Shared cross-runtime conformance tests for the Precono Python runtime."""

import json
from pathlib import Path

import pytest

from precono import (
    APPLICABILITIES,
    CLASSIFICATIONS,
    LEVELS,
    SEVERITIES,
    STATUSES,
    Baseline,
    Channel,
    Diagnostic,
    Diagnostics,
    Location,
    LogEvent,
    PreconoValidationError,
    Registry,
    SCHEMA_VERSION,
    StreamEnvelope,
    apply_policy,
    attestation,
    canonical_json,
    content_key,
    correlation_id_from_env,
    decode_stream,
    describe_profile,
    encode_stream,
    escalate_multiplicity,
    evaluate_policy,
    filter_by_artifacts,
    parse_policy,
    profile_digest,
    sink_from_env,
    to_lsp,
    to_lsp_code_actions,
    to_otlp,
    to_sarif,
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
    "stream_envelope": StreamEnvelope,
}

PROJECTIONS = {
    "sarif": lambda value, documents: to_sarif(value),
    "lsp": lambda value, documents: to_lsp(value, documents),
    "lsp_code_actions": lambda value, documents: to_lsp_code_actions(
        value, documents
    ),
    "otlp": lambda value, documents: to_otlp(value),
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


def parse_target(case):
    target = case["target"]
    if target in PARSERS:
        return PARSERS[target].from_dict(case["input"])
    if target == "policy":
        return parse_policy(case["input"])
    return None


def test_manifest_matches_schema_version():
    manifest = load("manifest.json")
    assert manifest["schema_version"] == SCHEMA_VERSION
    for relative in manifest["files"].values():
        assert (SUITE / relative).is_file(), relative


def test_valid_cases():
    for case in load("vectors/valid.json")["cases"]:
        assert validate(case["target"], case["input"]) == [], case["id"]
        model = parse_target(case)
        if model is not None:
            assert model is not None, case["id"]


def test_invalid_cases():
    for case in load("vectors/invalid.json")["cases"]:
        errors = validate(case["target"], case["input"])
        assert errors, case["id"]
        assert_expected(case["id"], errors, case["errors"])
        if case["target"] in PARSERS:
            with pytest.raises(PreconoValidationError):
                PARSERS[case["target"]].from_dict(case["input"])
        elif case["target"] == "policy":
            with pytest.raises(PreconoValidationError):
                parse_policy(case["input"])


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
        "classification": list(CLASSIFICATIONS),
        "applicability": list(APPLICABILITIES),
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
            elif name == "classification":
                for target, value, pointer in (
                    (
                        "diagnostic",
                        {
                            "code": "ACME_PARSE_ERROR",
                            "severity": "error",
                            "message": "m",
                            "source": "acme",
                            "classification": rejected,
                        },
                        "/classification",
                    ),
                    (
                        "channel",
                        {
                            "name": "globex.compile",
                            "level": "info",
                            "source": "globex",
                            "classification": rejected,
                        },
                        "/classification",
                    ),
                    (
                        "log_event",
                        {
                            "timestamp": "2026-12-29T02:00:00Z",
                            "channel": "globex.compile",
                            "level": "info",
                            "classification": rejected,
                        },
                        "/classification",
                    ),
                ):
                    assert (pointer, "enum") in error_pairs(
                        validate(target, value)
                    ), (name, rejected, target)
                continue
            elif name == "applicability":
                target = "diagnostic"
                value = {
                    "code": "ACME_PARSE_ERROR",
                    "severity": "error",
                    "message": "m",
                    "source": "acme",
                    "fix": {
                        "applicability": rejected,
                        "edits": [],
                    },
                }
                pointer = "/fix/applicability"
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
            errors = validate_with_registry(
                case["target"],
                case["input"],
                registered,
                strict=case.get("strict", False),
            )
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


def _diagnostics_value(payload):
    return Diagnostics.from_dict(payload)


def test_projection_cases():
    for case in load("vectors/projections.json")["cases"]:
        project = PROJECTIONS[case["target"]]
        documents = case.get("documents")
        payload = case["input"]
        assert project(payload, documents) == case["output"], case["id"]
        assert (
            project(_diagnostics_value(payload), documents) == case["output"]
        ), case["id"]


def test_derived_cases():
    for case in load("vectors/derived.json")["cases"]:
        operation = case["operation"]
        if operation == "content_key":
            diagnostic = Diagnostic.from_dict(case["input"])
            expected = case["output"]
            assert (
                content_key(diagnostic, input_digest=case.get("input_digest"))
                == expected
            ), case["id"]
            assert (
                content_key(case["input"], input_digest=case.get("input_digest"))
                == expected
            ), case["id"]
        elif operation == "filter_by_artifacts":
            values = [Diagnostic.from_dict(item) for item in case["input"]]
            filtered = filter_by_artifacts(values, case["artifacts"])
            assert [item.to_dict() for item in filtered] == case["output"], case["id"]
            assert (
                [item.to_dict() for item in filter_by_artifacts(case["input"], case["artifacts"])]
                == case["output"]
            ), case["id"]
        elif operation == "baseline_diff":
            baseline = Baseline.from_json(json.dumps(case["baseline"]))
            values = [Diagnostic.from_dict(item) for item in case["input"]]
            assert (
                baseline.diff(values, case.get("input_digest")) == case["output"]
            ), case["id"]
            assert (
                baseline.diff(case["input"], case.get("input_digest"))
                == case["output"]
            ), case["id"]
        elif operation == "baseline_update":
            baseline = Baseline.from_json(
                json.dumps(case.get("baseline", {"schema_version": "0.3.0", "keys": {}}))
            )
            values = [Diagnostic.from_dict(item) for item in case["input"]]
            assert (
                baseline.update(values, case.get("input_digest")).to_dict()
                == case["output"]
            ), case["id"]
        elif operation == "escalate_multiplicity":
            values = [Diagnostic.from_dict(item) for item in case["input"]]
            escalated = escalate_multiplicity(values, case.get("input_digest"))
            assert [item.to_dict() for item in escalated] == case["output"], case["id"]
        elif operation == "profile_digest":
            assert profile_digest(case["input"]) == case["output"], case["id"]
        elif operation == "attestation":
            assert (
                attestation(case["input"], case["tool"], case["input_digest"])
                == case["output"]
            ), case["id"]
            model = Diagnostics.from_dict(case["input"])
            assert (
                attestation(model, case["tool"], case["input_digest"])
                == case["output"]
            ), case["id"]
        elif operation == "resolve_code":
            registry = Registry(case["profiles"])
            assert registry.resolve_code(case["code"]) == case["output"], case["id"]
        elif operation == "describe_profile":
            assert describe_profile(case["input"]) == case["output"], case["id"]
        else:
            raise AssertionError("unknown derived operation: " + operation)


def test_policy_cases():
    for case in load("vectors/policy.json")["cases"]:
        if case["operation"] == "evaluate_policy":
            assert (
                evaluate_policy(case["policy"], case["message"], case["now"])
                == case["output"]
            ), case["id"]
        elif case["operation"] == "apply_policy":
            assert (
                apply_policy(case["policy"], case["messages"], case["now"])
                == case["output"]
            ), case["id"]
        else:
            raise AssertionError("unknown policy operation: " + case["operation"])


def test_stream_cases():
    for case in load("vectors/stream.json")["cases"]:
        operation = case["operation"]
        if operation == "encode_stream":
            assert (
                encode_stream(case["input"], **case.get("options", {}))
                == case["output"]
            ), case["id"]
        elif operation == "decode_stream":
            envelopes = decode_stream(case["input"])
            assert [envelope.to_dict() for envelope in envelopes] == case["output"], (
                case["id"]
            )
        elif operation == "sink_from_env":
            assert sink_from_env(case["env"]) == case["output"], case["id"]
        elif operation == "correlation_id_from_env":
            assert (
                correlation_id_from_env(case["env"]) == case["output"]
            ), case["id"]
        else:
            raise AssertionError("unknown stream operation: " + operation)
