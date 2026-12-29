"""Policy grammar and evaluation tests beyond the conformance goldens."""

import pytest

from precono import (
    Channel,
    Diagnostic,
    LogEvent,
    PreconoValidationError,
    apply_policy,
    evaluate_policy,
    parse_filter,
    parse_policy,
    parse_routing,
)


def diagnostic(**overrides):
    base = {
        "schema_version": "0.3.0",
        "code": "ACME_OTHER",
        "severity": "info",
        "message": "Other",
        "source": "acme",
    }
    base.update(overrides)
    return base


def test_parse_filter_returns_rules_and_trims_whitespace():
    rules = parse_filter(" relaton.* = warn , metanorma.compile=debug ")
    assert [(rule.selector, rule.level) for rule in rules] == [
        ("relaton.*", "warn"),
        ("metanorma.compile", "debug"),
    ]


@pytest.mark.parametrize(
    "expr",
    ["", "acme", "acme=verbose", "1acme=warn", "acme..x=warn", "acme=warn,"],
)
def test_parse_filter_rejects_invalid_syntax(expr):
    with pytest.raises(PreconoValidationError):
        parse_filter(expr)


def test_parse_routing_returns_rules():
    rules = parse_routing("metanorma.validate=>sarif://,*=>otlp://")
    assert [(rule.selector, rule.sink) for rule in rules] == [
        ("metanorma.validate", "sarif://"),
        ("*", "otlp://"),
    ]


def test_parse_routing_requires_arrow_separator():
    with pytest.raises(PreconoValidationError) as caught:
        parse_routing("metanorma.validate=>sarif://,*=otlp://")
    assert caught.value.errors[0].keyword == "pattern"


@pytest.mark.parametrize(
    "expr",
    [
        "",
        "acme",
        "acme=>http",
        "acme=>://bad",
        "acme=warn",
        "acme=otlp://",
        "acme=>jsonl://,",
    ],
)
def test_parse_routing_rejects_invalid_syntax(expr):
    with pytest.raises(PreconoValidationError):
        parse_routing(expr)


def test_parse_policy_validates_selectors_in_escalations_and_suppressions():
    with pytest.raises(PreconoValidationError):
        parse_policy(
            {
                "escalations": [
                    {"selector": "bad-selector!", "severity": "error"}
                ]
            }
        )
    with pytest.raises(PreconoValidationError):
        parse_policy(
            {
                "suppressions": [
                    {
                        "selector": "bad-selector!",
                        "owner": "ronald",
                        "expires": "2027-01-01T00:00:00Z",
                    }
                ]
            }
        )


def test_evaluate_policy_accepts_diagnostic_model():
    policy = {
        "schema_version": "0.3.0",
        "filter": "acme=warn",
        "routing": "acme=>jsonl://",
    }
    model = Diagnostic.from_dict(
        {
            "code": "ACME_OTHER",
            "severity": "warning",
            "message": "Warn",
            "source": "acme",
        }
    )
    decision = evaluate_policy(policy, model, "2026-12-29T00:00:00Z")
    assert decision == {
        "emit": True,
        "sinks": ["jsonl://"],
        "severity": "warning",
        "reason": None,
    }


def test_evaluate_policy_accepts_log_event_model():
    policy = {
        "schema_version": "0.3.0",
        "filter": "acme.compile=info",
        "routing": "acme=>otlp://",
    }
    event = LogEvent.from_dict(
        {
            "timestamp": "2026-12-29T02:00:00Z",
            "channel": "acme.compile",
            "level": "debug",
        }
    )
    decision = evaluate_policy(policy, event, "2026-12-29T00:00:00Z")
    assert decision["emit"] is False
    assert decision["reason"] == "filter"
    assert decision["severity"] is None
    assert decision["sinks"] == ["otlp://"]


def test_evaluate_policy_channel_candidates():
    policy = {
        "schema_version": "0.3.0",
        "routing": "acme.compile=>sarif://",
    }
    channel = {
        "schema_version": "0.3.0",
        "name": "acme.compile",
        "level": "info",
        "source": "acme",
    }
    decision = evaluate_policy(policy, channel, "2026-12-29T00:00:00Z")
    assert decision == {
        "emit": True,
        "sinks": ["sarif://"],
        "severity": None,
        "reason": None,
    }


def test_suppression_expires_equal_to_now_is_active():
    policy = {
        "schema_version": "0.3.0",
        "suppressions": [
            {
                "selector": "ACME_OTHER",
                "owner": "ronald",
                "expires": "2027-01-01T00:00:00Z",
            }
        ],
    }
    active = evaluate_policy(policy, diagnostic(), "2027-01-01T00:00:00Z")
    assert active["emit"] is False
    assert active["reason"] == "suppression"
    expired = evaluate_policy(policy, diagnostic(), "2027-01-01T00:00:01Z")
    assert expired["emit"] is True


def test_suppression_timezone_offsets_compare_instants():
    policy = {
        "schema_version": "0.3.0",
        "suppressions": [
            {
                "selector": "ACME_OTHER",
                "owner": "ronald",
                "expires": "2027-01-01T08:00:00+08:00",
            }
        ],
    }
    # 2027-01-01T00:00:00Z == 2027-01-01T08:00:00+08:00
    active = evaluate_policy(policy, diagnostic(), "2027-01-01T00:00:00Z")
    assert active["reason"] == "suppression"
    expired = evaluate_policy(policy, diagnostic(), "2027-01-01T00:00:01Z")
    assert expired["emit"] is True


def test_escalation_tie_last_wins_and_path_semantics():
    policy = {
        "schema_version": "0.3.0",
        "escalations": [
            {"selector": "acme", "severity": "error"},
            {"selector": "ACME_OTHER", "severity": "warning"},
        ],
    }
    decision = evaluate_policy(policy, diagnostic(), "2026-12-29T00:00:00Z")
    assert decision["severity"] == "warning"

    # relaton.* matches relaton.compile but not relaton
    policy_path = {
        "schema_version": "0.3.0",
        "escalations": [{"selector": "acme.*", "severity": "error"}],
    }
    assert (
        evaluate_policy(policy_path, diagnostic(), "2026-12-29T00:00:00Z")[
            "severity"
        ]
        == "info"
    )
    event = {
        "schema_version": "0.3.0",
        "timestamp": "2026-12-29T02:00:00Z",
        "channel": "acme.compile",
        "level": "info",
    }
    assert (
        evaluate_policy(policy_path, event, "2026-12-29T00:00:00Z")["severity"]
        is None
    )


def test_apply_policy_zero_budget_and_absent_budget():
    policy = {"schema_version": "0.3.0", "budget": {"max": 0}}
    decisions = apply_policy(policy, [diagnostic()], "2026-12-29T00:00:00Z")
    assert decisions == [
        {
            "emit": False,
            "sinks": [],
            "severity": "info",
            "reason": "budget",
        }
    ]
    no_budget = apply_policy(
        {"schema_version": "0.3.0"},
        [diagnostic(), diagnostic(code="ACME_OTHER", message="Two")],
        "2026-12-29T00:00:00Z",
    )
    assert [decision["emit"] for decision in no_budget] == [True, True]


def test_evaluate_policy_does_not_mutate_inputs():
    policy = {
        "schema_version": "0.3.0",
        "escalations": [{"selector": "*", "severity": "error"}],
    }
    message = diagnostic()
    snapshot_policy = {k: v for k, v in policy.items()}
    snapshot_message = dict(message)
    evaluate_policy(policy, message, "2026-12-29T00:00:00Z")
    assert policy == snapshot_policy
    assert message == snapshot_message


def test_channel_model_in_filter_is_not_affected():
    policy = {"schema_version": "0.3.0", "filter": "*=error"}
    channel = Channel.from_dict(
        {"name": "acme.compile", "level": "info", "source": "acme"}
    )
    decision = evaluate_policy(policy, channel, "2026-12-29T00:00:00Z")
    assert decision["emit"] is True
