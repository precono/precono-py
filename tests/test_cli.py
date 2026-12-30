"""CLI tests for precono validate / canonicalize / collect."""

import json
import os
import subprocess
import sys
from pathlib import Path

from precono import canonical_json
from precono.cli import main
from precono.version import VERSION


def diagnostic(code="ACME_PARSE_ERROR", **overrides):
    base = {
        "code": code,
        "severity": "error",
        "message": "Unexpected token",
        "source": "acme",
    }
    base.update(overrides)
    return base


PROFILE = {
    "profile": "acme",
    "profile_version": "0.3.0",
    "schema_version": "0.3.0",
    "source": "acme",
    "codes": {
        "ACME_PARSE_ERROR": {
            "source": "acme",
            "summary": "Parse error.",
        }
    },
    "extensions": {"acme.run_id": {"type": "string"}},
}


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def test_validate_ok(capsys, tmp_path):
    path = write_json(tmp_path / "diag.json", diagnostic())
    assert main(["validate", str(path)]) == 0
    out, err = capsys.readouterr()
    assert out == ""
    assert err == ""


def test_validate_reports_errors_and_exit_code(capsys, tmp_path):
    path = write_json(
        tmp_path / "bad.json", diagnostic(severity="critical")
    )
    assert main(["validate", str(path)]) == 1
    out, err = capsys.readouterr()
    assert "/severity [enum]" in out
    assert err == ""


def test_validate_jsonl_and_envelope_documents(capsys, tmp_path):
    lines = [
        json.dumps(diagnostic()),
        json.dumps(
            {
                "message": {
                    "timestamp": "2026-12-29T02:00:00Z",
                    "channel": "acme.compile",
                    "level": "info",
                }
            }
        ),
    ]
    path = tmp_path / "stream.jsonl"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert main(["validate", str(path)]) == 0


def test_validate_missing_file_exit_code_2(capsys, tmp_path):
    assert main(["validate", str(tmp_path / "missing.json")]) == 2
    _, err = capsys.readouterr()
    assert "precono:" in err


def test_validate_invalid_json_exit_code_1(capsys, tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{not json}", encoding="utf-8")
    assert main(["validate", str(path)]) == 1


def test_validate_unknown_document_shape_exit_code_1(capsys, tmp_path):
    path = write_json(tmp_path / "unknown.json", {"foo": "bar"})
    assert main(["validate", str(path)]) == 1
    out, _ = capsys.readouterr()
    assert "/ [type]" in out


def test_validate_profile_strict_unknown_code(capsys, tmp_path):
    profile_path = write_json(tmp_path / "profile.json", PROFILE)
    diagnostic_path = write_json(
        tmp_path / "d.json", diagnostic(code="ACME_OTHER")
    )
    assert (
        main(
            [
                "validate",
                "--profile",
                str(profile_path),
                str(diagnostic_path),
            ]
        )
        == 0
    )
    assert (
        main(
            [
                "validate",
                "--profile",
                str(profile_path),
                "--strict",
                str(diagnostic_path),
            ]
        )
        == 1
    )
    out, _ = capsys.readouterr()
    assert "/code [unknown_code]" in out


def test_validate_registry_file_list_of_profiles(capsys, tmp_path):
    registry_path = write_json(tmp_path / "registry.json", {"profiles": [PROFILE]})
    diagnostic_path = write_json(
        tmp_path / "d.json",
        diagnostic(metadata={"acme.run_id": "run-1"}),
    )
    assert (
        main(
            [
                "validate",
                "--registry",
                str(registry_path),
                str(diagnostic_path),
            ]
        )
        == 0
    )
    bad_path = write_json(
        tmp_path / "bad.json",
        diagnostic(metadata={"acme.unknown": "x"}),
    )
    assert (
        main(
            [
                "validate",
                "--registry",
                str(registry_path),
                str(bad_path),
            ]
        )
        == 1
    )
    out, _ = capsys.readouterr()
    assert "/metadata/acme.unknown [undeclared_extension]" in out


def test_validate_invalid_profile_exit_code_1(capsys, tmp_path):
    profile_path = write_json(tmp_path / "profile.json", {"profile": "acme"})
    diagnostic_path = write_json(tmp_path / "d.json", diagnostic())
    assert (
        main(
            [
                "validate",
                "--profile",
                str(profile_path),
                str(diagnostic_path),
            ]
        )
        == 1
    )


def test_validate_stream_envelope_with_registry_strict(capsys, tmp_path):
    profile_path = write_json(tmp_path / "profile.json", PROFILE)
    envelope = {
        "schema_version": "0.3.0",
        "message": diagnostic(code="ACME_OTHER"),
    }
    path = write_json(tmp_path / "env.json", envelope)
    assert (
        main(
            [
                "validate",
                "--profile",
                str(profile_path),
                "--strict",
                str(path),
            ]
        )
        == 1
    )
    out, _ = capsys.readouterr()
    assert "/message/code [unknown_code]" in out


def test_canonicalize(capsys, tmp_path):
    path = write_json(tmp_path / "doc.json", {"b": 1, "a": [2, 1]})
    assert main(["canonicalize", str(path)]) == 0
    out, _ = capsys.readouterr()
    assert out == canonical_json({"b": 1, "a": [2, 1]}) + "\n"


def test_canonicalize_errors(capsys, tmp_path):
    broken = tmp_path / "broken.json"
    broken.write_text("{", encoding="utf-8")
    assert main(["canonicalize", str(broken)]) == 1
    assert main(["canonicalize", str(tmp_path / "missing.json")]) == 2


def test_collect_merge_json_and_jsonl(capsys, tmp_path):
    bare = write_json(tmp_path / "bare.json", diagnostic())
    payload = write_json(
        tmp_path / "payload.json",
        {
            "diagnostics": [
                diagnostic(code="ACME_NOTICE", severity="info"),
                diagnostic(code="ACME_WARN", severity="warning"),
            ]
        },
    )
    envelope_path = tmp_path / "envelope.jsonl"
    envelope_path.write_text(
        "\n".join(
            [
                json.dumps(
                    {"message": diagnostic(code="ACME_OTHER")}
                ),
                json.dumps(
                    {
                        "message": {
                            "timestamp": "2026-12-29T02:00:00Z",
                            "channel": "acme.compile",
                            "level": "info",
                        }
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    assert (
        main(
            [
                "collect",
                "--merge",
                str(bare),
                str(payload),
                str(envelope_path),
            ]
        )
        == 0
    )
    out, _ = capsys.readouterr()
    parsed = json.loads(out)
    assert parsed["schema_version"] == "0.3.0"
    assert [item["code"] for item in parsed["diagnostics"]] == [
        "ACME_PARSE_ERROR",
        "ACME_NOTICE",
        "ACME_WARN",
        "ACME_OTHER",
    ]
    assert all(
        item["schema_version"] == "0.3.0" for item in parsed["diagnostics"]
    )


def test_collect_output_file_and_strict(capsys, tmp_path):
    profile_path = write_json(tmp_path / "profile.json", PROFILE)
    input_path = write_json(tmp_path / "d.json", diagnostic())
    output_path = tmp_path / "out.json"
    assert (
        main(
            [
                "collect",
                "--merge",
                "--profile",
                str(profile_path),
                "--strict",
                "--output",
                str(output_path),
                str(input_path),
            ]
        )
        == 0
    )
    parsed = json.loads(output_path.read_text(encoding="utf-8"))
    assert len(parsed["diagnostics"]) == 1

    unknown = write_json(tmp_path / "other.json", diagnostic(code="ACME_OTHER"))
    assert (
        main(
            [
                "collect",
                "--merge",
                "--profile",
                str(profile_path),
                "--strict",
                str(unknown),
            ]
        )
        == 1
    )


def test_collect_requires_merge(capsys, tmp_path):
    path = write_json(tmp_path / "d.json", diagnostic())
    assert main(["collect", str(path)]) == 2
    _, err = capsys.readouterr()
    assert "--merge" in err


def test_collect_rejects_invalid_input(capsys, tmp_path):
    path = write_json(tmp_path / "bad.json", diagnostic(severity="critical"))
    assert main(["collect", "--merge", str(path)]) == 1


def test_usage_errors_return_2():
    assert main([]) == 2
    assert main(["validate"]) == 2
    assert main(["bogus"]) == 2


def test_python_m_precono_entry_point(tmp_path):
    path = write_json(tmp_path / "doc.json", {"b": 1, "a": 2})
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(root / "src") + os.pathsep + env.get("PYTHONPATH", "")
    result = subprocess.run(
        [sys.executable, "-m", "precono", "canonicalize", str(path)],
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 0
    assert result.stdout == '{"a":2,"b":1}\n'


def test_schema_lists_and_prints_embedded_schemas(capsys):
    assert main(["schema"]) == 0
    out, _ = capsys.readouterr()
    names = out.split()
    assert "diagnostic" in names
    assert "stream_envelope" in names
    assert "policy" in names
    assert "enums" in names
    assert "dictionary_data" in names
    assert "manifest" in names

    assert main(["schema", "diagnostic"]) == 0
    out, _ = capsys.readouterr()
    document = json.loads(out)
    assert document["$id"].endswith("/schema/0.3/diagnostic.schema.json")

    assert main(["schema", "manifest"]) == 0
    out, _ = capsys.readouterr()
    assert json.loads(out)["schema_version"] == "0.3.0"

    assert main(["schema", "nope"]) == 2


def test_version_flags(capsys):
    assert main(["--version"]) == 0
    out, _ = capsys.readouterr()
    assert out.strip() == VERSION
    assert main(["version"]) == 0
    out, _ = capsys.readouterr()
    assert out.strip() == VERSION


def test_detect_document_target_canonical(capsys, tmp_path):
    # message missing its required "code" still dispatches to diagnostic
    path = write_json(
        tmp_path / "d.json",
        {"severity": "error", "message": "m", "source": "acme"},
    )
    assert main(["validate", str(path)]) == 1
    out, _ = capsys.readouterr()
    assert "/code [required]" in out
    # provenance and policy targets are detected
    prov = write_json(
        tmp_path / "p.json",
        {"tool": {"name": "acme"}, "schema_version": "0.3.0"},
    )
    assert main(["validate", str(prov)]) == 1
    out, _ = capsys.readouterr()
    assert "/input_digest [required]" in out
    pol = write_json(tmp_path / "pol.json", {"schema_version": "0.3.0", "sampling": {"rate": 2}})
    assert main(["validate", str(pol)]) == 1
    out, _ = capsys.readouterr()
    assert "/sampling/rate [maximum]" in out
    # an envelope may carry timestamp/correlation_id and is still an envelope
    envelope = write_json(
        tmp_path / "env.json",
        {"timestamp": "2026-12-29T02:00:00Z", "correlation_id": "c1", "message": diagnostic()},
    )
    assert main(["validate", str(envelope)]) == 0
    # an envelope with an invalid message reports /message/... errors
    bad_env = write_json(
        tmp_path / "bad-env.json",
        {"message": {"severity": "critical", "message": "m", "source": "acme"}},
    )
    assert main(["validate", str(bad_env)]) == 1
    out, _ = capsys.readouterr()
    assert "/message/severity [enum]" in out


def fix_payload(artifact, applicability="safe", replacement="X"):
    return diagnostic(
        fix={
            "applicability": applicability,
            "edits": [
                {
                    "location": {
                        "artifact": artifact,
                        "range": {
                            "start": {"offset": 0},
                            "end": {"offset": 5},
                        },
                    },
                    "replacement": replacement,
                }
            ],
        }
    )


def test_fix_prints_canonical_result_without_writing(capsys, tmp_path):
    artifact = tmp_path / "a.txt"
    artifact.write_text("hello world", encoding="utf-8")
    diagnostics = write_json(
        tmp_path / "d.json",
        {"schema_version": "0.3.0", "diagnostics": [fix_payload(str(artifact))]},
    )
    assert main(["fix", str(diagnostics), str(artifact)]) == 0
    out, err = capsys.readouterr()
    expected = {
        "sources": {str(artifact): "X world"},
        "applied": 1,
        "skipped": 0,
    }
    assert json.loads(out) == expected
    assert out == canonical_json(expected) + "\n"
    assert err == ""
    assert artifact.read_text(encoding="utf-8") == "hello world"


def test_fix_accepts_array_and_in_place_unsafe(capsys, tmp_path):
    artifact = tmp_path / "a.txt"
    artifact.write_text("hello world", encoding="utf-8")
    diagnostics = write_json(
        tmp_path / "d.json",
        [fix_payload(str(artifact), applicability="unsafe")],
    )
    assert main(["fix", str(diagnostics), str(artifact)]) == 0
    out, _ = capsys.readouterr()
    assert json.loads(out)["applied"] == 0
    assert (
        main(["fix", "--unsafe", "--in-place", str(diagnostics), str(artifact)])
        == 0
    )
    out, _ = capsys.readouterr()
    assert json.loads(out)["applied"] == 1
    assert artifact.read_text(encoding="utf-8") == "X world"


def test_fix_exit_codes(capsys, tmp_path):
    artifact = tmp_path / "a.txt"
    artifact.write_text("hello world", encoding="utf-8")
    broken = tmp_path / "broken.json"
    broken.write_text("{", encoding="utf-8")
    assert main(["fix", str(broken), str(artifact)]) == 1
    not_payload = write_json(tmp_path / "not.json", {"foo": 1})
    assert main(["fix", str(not_payload), str(artifact)]) == 1
    good = write_json(tmp_path / "d.json", [])
    assert main(["fix", str(tmp_path / "missing.json"), str(artifact)]) == 2
    assert main(["fix", str(good), str(tmp_path / "missing.txt")]) == 2


def test_migrate_prints_canonical_migrated_document(capsys, tmp_path):
    path = write_json(
        tmp_path / "doc.json",
        {
            "schema_version": "0.1.0",
            "code": "ACME_PARSE_ERROR",
            "severity": "error",
            "message": "Bad token",
            "source": "acme",
            "location": {"document": "sources/a.adoc", "line": 2, "column": 1},
        },
    )
    assert main(["migrate", str(path)]) == 0
    out, err = capsys.readouterr()
    expected = {
        "schema_version": "0.3.0",
        "code": "ACME_PARSE_ERROR",
        "severity": "error",
        "message": "Bad token",
        "source": "acme",
        "location": {
            "artifact": "sources/a.adoc",
            "range": {
                "start": {"line": 2, "column": 1},
                "end": {"line": 2, "column": 1},
            },
        },
    }
    assert json.loads(out) == expected
    assert out == canonical_json(expected) + "\n"
    assert err == ""


def test_migrate_exit_codes(capsys, tmp_path):
    broken = tmp_path / "broken.json"
    broken.write_text("{", encoding="utf-8")
    assert main(["migrate", str(broken)]) == 1
    assert main(["migrate", str(tmp_path / "missing.json")]) == 2


def test_fix_and_migrate_usage_errors():
    assert main(["fix"]) == 2
    assert main(["migrate"]) == 2
