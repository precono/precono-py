"""Native PyO3 core behavior and fallback on values outside Rust JSON ranges."""

import json

import pytest

import precono
from precono import canonical_json, schema, validate, validate_profile


def test_big_integer_falls_back_to_python_validator():
    big = 10**400
    value = {
        "code": "ACME_PARSE_ERROR",
        "severity": "error",
        "message": "m",
        "source": "acme",
        "future_field": big,
    }
    assert validate("diagnostic", value) == []
    assert isinstance(
        validate_profile({"profile": "example", "source": "example", "future": big}),
        list,
    )


def test_canonical_json_rejects_out_of_range_number():
    with pytest.raises((ValueError, OverflowError)):
        canonical_json({"b": 10**400, "a": 1})


def test_schema_access_matches_core_version():
    assert schema.schema_version() == precono.SCHEMA_VERSION
    assert schema.schema_target_text("manifest")

    try:
        from precono import _native
    except ImportError:
        return
    assert _native.schema_version() == precono.SCHEMA_VERSION
    assert json.loads(schema.schema_target_text("diagnostic")) == schema.document_for(
        "diagnostic"
    )
