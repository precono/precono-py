"""Regression tests for embedded schema loading without file I/O at import time."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from precono import _schema_data


def test_embedded_sources_match_schema_submodule():
    root = Path(__file__).resolve().parents[1]
    schema_root = root / "precono-schema"
    for path in sorted((schema_root / "schema").glob("*.json")):
        assert _schema_data.SOURCES[path.name] == path.read_text(encoding="utf-8")
    assert _schema_data.SOURCES["manifest.json"] == (
        schema_root / "manifest.json"
    ).read_text(encoding="utf-8")


def test_import_and_validation_do_not_open_schema_files():
    root = Path(__file__).resolve().parents[1]
    script = """
import json
import pathlib

def blocked(self, *args, **kwargs):
    raise AssertionError("Path.open called during import: %r" % (self,))

pathlib.Path.open = blocked
import precono
assert precono.validate("diagnostic", {
    "code": "ACME_PARSE_ERROR",
    "severity": "error",
    "message": "x",
    "source": "acme",
}) == []
from precono.schema import schema_target_text
assert json.loads(schema_target_text("manifest"))["schema_version"] == "0.3.0"
assert precono.enum_values("severity")[0] == "error"
print("ok")
"""
    env = dict(os.environ)
    env["PYTHONPATH"] = str(root / "src")
    result = subprocess.run(
        [sys.executable, "-c", script],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ok"
