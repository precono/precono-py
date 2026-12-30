"""Focused tests for SARIF 2.1.0 ingestion edge cases beyond shared vectors."""

import copy

from precono import from_sarif


def log_with(results, driver=None, **run_overrides):
    run = {"results": results, **run_overrides}
    if driver is not None:
        run["tool"] = {"driver": driver}
    return {"runs": [run]}


def diagnostic(result, driver=None):
    payload = from_sarif(log_with([result], driver))
    assert payload["schema_version"] == "0.3.0"
    assert len(payload["diagnostics"]) == 1
    return payload["diagnostics"][0]


def test_non_log_inputs_and_results_are_skipped():
    empty = {"schema_version": "0.3.0", "diagnostics": []}
    assert from_sarif(None) == empty
    assert from_sarif("nope") == empty
    assert from_sarif([None, 42, {}, {"runs": "bad"}]) == empty
    payload = from_sarif(
        {
            "runs": [
                None,
                {"results": [None, {"ruleId": "R1", "message": {"text": "ok"}}]},
            ]
        }
    )
    assert [item["code"] for item in payload["diagnostics"]] == ["R1"]


def test_normalization_is_ascii_only():
    item = diagnostic(
        {"ruleId": "\u00dftest", "message": {"text": "m"}},
        {"name": "\u00dcber-Tool"},
    )
    assert item["source"] == "ber_tool"
    assert item["code"] == "TEST"
    assert item["metadata"] == {"sarif_rule_id": "\u00dftest"}

    item = diagnostic({"ruleId": "\u00e9", "message": {"text": "m"}})
    assert item["code"] == "SARIF_UNKNOWN"
    assert item["metadata"] == {"sarif_rule_id": "\u00e9"}

    item = diagnostic({"ruleId": "R1", "message": {"text": "m"}}, {"name": 5})
    assert item["source"] == "sarif"


def test_region_coordinates_require_positive_integers():
    item = diagnostic(
        {
            "ruleId": "R1",
            "message": {"text": "m"},
            "locations": [
                {
                    "physicalLocation": {
                        "artifactLocation": {"uri": "a.txt"},
                        "region": {"startLine": 0, "startColumn": 3},
                    }
                }
            ],
        }
    )
    assert item["location"] == {"artifact": "a.txt"}

    item = diagnostic(
        {
            "ruleId": "R1",
            "message": {"text": "m"},
            "locations": [
                {
                    "physicalLocation": {
                        "region": {"startLine": True, "startColumn": 3.0}
                    }
                }
            ],
        }
    )
    assert "location" not in item


def test_region_end_column_rules():
    def range_for(region):
        item = diagnostic(
            {
                "ruleId": "R1",
                "message": {"text": "m"},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": "a"},
                            "region": region,
                        }
                    }
                ],
            }
        )
        return item["location"]["range"]

    assert range_for({"startLine": 5, "startColumn": 2, "endLine": 5}) == {
        "start": {"line": 5, "column": 2},
        "end": {"line": 5, "column": 2},
    }
    assert range_for({"startLine": 5, "startColumn": 2, "endLine": 6}) == {
        "start": {"line": 5, "column": 2},
        "end": {"line": 6},
    }
    assert range_for(
        {"startLine": 5, "startColumn": 2, "endLine": 6, "endColumn": 4}
    ) == {
        "start": {"line": 5, "column": 2},
        "end": {"line": 6, "column": 4},
    }
    assert range_for({"startLine": 5, "startColumn": 2, "endColumn": 9}) == {
        "start": {"line": 5, "column": 2},
        "end": {"line": 5, "column": 9},
    }


def test_unknown_level_does_not_fall_back_to_rule_default():
    item = diagnostic(
        {"ruleId": "E1", "level": "bogus", "message": {"text": "m"}},
        {
            "name": "t",
            "rules": [{"id": "E1", "defaultConfiguration": {"level": "error"}}],
        },
    )
    assert item["severity"] == "warning"


def test_empty_rule_id_uses_rule_index():
    item = diagnostic(
        {"ruleId": "", "ruleIndex": 0, "message": {"text": "m"}},
        {"name": "t", "rules": [{"id": "A.B"}]},
    )
    assert item["code"] == "A_B"
    assert item["metadata"] == {"sarif_rule_id": "A.B"}


def test_rule_id_kept_when_rule_index_resolves_rule():
    item = diagnostic(
        {"ruleId": "unknown.rule", "ruleIndex": 0, "message": {"text": "m"}},
        {
            "name": "t",
            "rules": [
                {"id": "Known", "defaultConfiguration": {"level": "error"}}
            ],
        },
    )
    assert item["code"] == "UNKNOWN_RULE"
    assert item["severity"] == "error"
    assert item["metadata"] == {"sarif_rule_id": "unknown.rule"}


def test_invalid_rule_index_is_ignored():
    for index in (-1, 1, True, 0.0, "0"):
        item = diagnostic(
            {"ruleId": "", "ruleIndex": index, "message": {"text": "m"}},
            {"name": "t", "rules": [{"id": "A"}]},
        )
        assert item["code"] == "SARIF_UNKNOWN"
        assert item["severity"] == "warning"
        assert "metadata" not in item


def test_non_object_rule_entry_is_tolerated():
    item = diagnostic(
        {"ruleId": "", "ruleIndex": 0, "message": {"text": "m"}},
        {"name": "t", "rules": ["not a rule"]},
    )
    assert item["code"] == "SARIF_UNKNOWN"
    assert item["severity"] == "warning"


def test_suppressions_require_non_empty_array():
    assert "status" not in diagnostic(
        {"ruleId": "R1", "message": {"text": "m"}, "suppressions": "yes"}
    )
    assert "status" not in diagnostic(
        {"ruleId": "R1", "message": {"text": "m"}, "suppressions": []}
    )
    assert (
        diagnostic(
            {"ruleId": "R1", "message": {"text": "m"}, "suppressions": [None]}
        )["status"]
        == "suppressed"
    )


def test_fix_edge_cases():
    result = {
        "ruleId": "R1",
        "message": {"text": "m"},
        "fixes": [
            {"description": {"markdown": "**fix**"}, "artifactChanges": []},
            {"description": {"text": "ignored"}},
        ],
    }
    assert "fix" not in diagnostic(result)

    result["fixes"] = [
        {
            "description": {"markdown": "**fix**", "text": ""},
            "artifactChanges": [
                "bad",
                {
                    "artifactLocation": {"uri": ""},
                    "replacements": [{"deletedRegion": {"startLine": 1}}],
                },
                {
                    "artifactLocation": {"uri": "a"},
                    "replacements": [
                        {
                            "deletedRegion": {"startLine": 1},
                            "insertedContent": {"text": "x"},
                        },
                        {"deletedRegion": {"startLine": 2, "startColumn": 3}},
                        {"deletedRegion": {"startLine": 0}},
                    ],
                },
            ],
        }
    ]
    item = diagnostic(result)
    assert item["fix"] == {
        "applicability": "unsafe",
        "rationale": "**fix**",
        "edits": [
            {
                "location": {
                    "artifact": "a",
                    "range": {
                        "start": {"line": 1},
                        "end": {"line": 1},
                    },
                },
                "replacement": "x",
            },
            {
                "location": {
                    "artifact": "a",
                    "range": {
                        "start": {"line": 2, "column": 3},
                        "end": {"line": 2, "column": 3},
                    },
                }
            },
        ],
    }


def test_first_fix_must_be_an_object():
    result = {
        "ruleId": "R1",
        "message": {"text": "m"},
        "fixes": [
            "not a fix",
            {
                "description": {"text": "valid but second"},
                "artifactChanges": [
                    {
                        "artifactLocation": {"uri": "a"},
                        "replacements": [{"deletedRegion": {"startLine": 1}}],
                    }
                ],
            },
        ],
    }
    assert "fix" not in diagnostic(result)


def test_related_locations_edge_cases():
    item = diagnostic(
        {"ruleId": "R1", "message": {"text": "m"}, "relatedLocations": "nope"}
    )
    assert "related" not in item

    item = diagnostic(
        {
            "ruleId": "R1",
            "message": {"text": "m"},
            "relatedLocations": [
                None,
                {"physicalLocation": {"artifactLocation": {"uri": ""}}},
                {"message": {"text": ""}},
                {"message": {"markdown": "md"}},
            ],
        }
    )
    assert item["related"] == [{"code": "R1", "message": "md"}]


def test_input_not_mutated():
    sarif = log_with(
        [{"ruleId": "R1", "message": {"text": "m"}}], {"name": "t"}
    )
    original = copy.deepcopy(sarif)
    from_sarif(sarif)
    assert sarif == original
