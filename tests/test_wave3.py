"""Focused tests for wave-3 helper edge cases beyond the shared vectors."""

import precono
from precono import (
    Diagnostic,
    apply_fixes,
    migrate,
    to_agent_context,
    to_junit,
)


def make_diagnostic(applicability="safe", edits=None, **overrides):
    base = {
        "code": "ACME_FIX",
        "severity": "error",
        "message": "m",
        "source": "acme",
        "fix": {"applicability": applicability, "edits": edits or []},
    }
    base.update(overrides)
    return base


def edit(artifact, start, end, replacement=None):
    payload = {
        "location": {
            "artifact": artifact,
            "range": {
                "start": {"offset": start},
                "end": {"offset": end},
            },
        }
    }
    if replacement is not None:
        payload["replacement"] = replacement
    return payload


def test_apply_fixes_manual_never_applied_even_unsafe():
    diagnostics = [
        make_diagnostic(
            applicability="manual",
            edits=[edit("a.txt", 0, 5, "X")],
        )
    ]
    result = apply_fixes({"a.txt": "hello world"}, diagnostics, unsafe=True)
    assert result == {
        "sources": {"a.txt": "hello world"},
        "applied": 0,
        "skipped": 1,
    }


def test_apply_fixes_applies_out_of_order_non_overlapping_edits():
    diagnostics = [
        make_diagnostic(
            edits=[
                edit("a.txt", 5, 11, "B"),
                edit("a.txt", 0, 5, "A"),
            ]
        )
    ]
    result = apply_fixes({"a.txt": "hello world"}, diagnostics)
    assert result["sources"] == {"a.txt": "AB"}
    assert result["applied"] == 2
    assert result["skipped"] == 0


def test_apply_fixes_accepts_diagnostic_models():
    diagnostic = Diagnostic.from_dict(
        make_diagnostic(edits=[edit("a.txt", 0, 5, "X")])
    )
    result = apply_fixes({"a.txt": "hello world"}, [diagnostic])
    assert result["sources"] == {"a.txt": "X world"}


def test_migrate_span_wins_over_line_column():
    document = {
        "document": "a.adoc",
        "span": {"start": 1, "end": 3},
        "line": 9,
        "column": 9,
        "acme.flag": True,
    }
    assert migrate(document) == {
        "artifact": "a.adoc",
        "range": {"start": {"offset": 1}, "end": {"offset": 3}},
        "acme.flag": True,
    }


def test_migrate_root_not_a_location_with_other_keys():
    document = {
        "document": "keep",
        "line": 1,
        "severity": "error",
    }
    assert migrate(document) == document


def test_migrate_preserves_existing_artifact_and_range():
    document = {
        "location": {
            "document": "old.adoc",
            "artifact": "new.adoc",
            "span": {"start": 0, "end": 2},
            "range": {
                "start": {"offset": 4},
                "end": {"offset": 6},
            },
        }
    }
    assert migrate(document)["location"] == {
        "artifact": "new.adoc",
        "range": {"start": {"offset": 4}, "end": {"offset": 6}},
    }


def test_to_agent_context_accepts_models():
    diagnostics = [
        Diagnostic.from_dict(make_diagnostic()),
    ]
    assert to_agent_context(diagnostics) == (
        "precono diagnostics: 1 of 1\n"
        "- [error] ACME_FIX: m\n"
        "  fix(safe)\n"
    )


def test_junit_escapes_apostrophes_and_empty_location():
    diagnostics = [
        {
            "code": "ACME_ERR",
            "severity": "error",
            "message": "it's bad",
            "source": "acme",
        }
    ]
    assert to_junit(diagnostics) == (
        '<testsuite name="precono" tests="1" failures="1" skipped="0">\n'
        '  <testcase classname="precono" name="ACME_ERR">\n'
        '    <failure message="it&apos;s bad" type="error"></failure>\n'
        "  </testcase>\n"
        "</testsuite>\n"
    )


def test_wave3_names_are_exported():
    for name in (
        "negotiate_schema",
        "profile_trust",
        "apply_fixes",
        "to_agent_context",
        "migrate",
        "to_github_annotations",
        "to_junit",
        "to_checkstyle",
        "to_codeclimate",
    ):
        assert name in precono.__all__
        assert hasattr(precono, name)
