"""Basic model tests for the Precono Python runtime."""

import pytest

from precono import (
    Diagnostic,
    PreconoValidationError,
    validate,
)


def minimal():
    return {
        "code": "ACME_PARSE_ERROR",
        "severity": "error",
        "message": "Unexpected token at line 1",
        "source": "acme",
    }


def test_from_dict_applies_schema_version_default():
    diagnostic = Diagnostic.from_dict(minimal())
    assert diagnostic.schema_version == "0.2.0"
    assert diagnostic.to_dict() == dict(minimal(), schema_version="0.2.0")


def test_from_dict_raises_on_invalid_attributes():
    invalid = dict(minimal(), severity="critical")
    with pytest.raises(PreconoValidationError) as caught:
        Diagnostic.from_dict(invalid)
    assert ("/severity", "enum") in [
        (error.pointer, error.keyword) for error in caught.value.errors
    ]


def test_nested_location_and_related_parse():
    diagnostic = Diagnostic.from_dict(
        dict(
            minimal(),
            location={
                "artifact": "sources/a.adoc",
                "range": {"start": {"offset": 0}, "end": {"offset": 4}},
            },
            related=[{"code": "ACME_ITEM_NOT_FOUND", "message": "See also"}],
            notes=["Note one."],
        )
    )
    assert diagnostic.location.artifact == "sources/a.adoc"
    assert diagnostic.location.range.end.offset == 4
    assert diagnostic.related[0].code == "ACME_ITEM_NOT_FOUND"


def test_unknown_fields_round_trip_through_unmapped():
    diagnostic = Diagnostic.from_dict(
        dict(minimal(), future_flag=True, unmapped={"alpha": 1})
    )
    assert diagnostic.unmapped == {"future_flag": True, "alpha": 1}
    assert diagnostic.to_dict() == dict(
        minimal(), schema_version="0.2.0", future_flag=True, alpha=1
    )


def test_validate_reports_required_pointer():
    errors = validate("diagnostic", {"severity": "error", "message": "m", "source": "acme"})
    assert ("/code", "required") in [(error.pointer, error.keyword) for error in errors]
