"""Tests for deterministic release SBOM generation."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def test_generate_sbom_is_deterministic_and_valid(tmp_path):
    root = Path(__file__).resolve().parents[1]
    first = tmp_path / "one.json"
    second = tmp_path / "two.json"
    for output in (first, second):
        result = subprocess.run(
            [
                sys.executable,
                str(root / "scripts" / "generate_sbom.py"),
                str(root / "pyproject.toml"),
                str(root / "src" / "precono" / "version.py"),
                str(output),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
    assert first.read_bytes() == second.read_bytes()
    document = json.loads(first.read_text(encoding="utf-8"))
    assert document["bomFormat"] == "CycloneDX"
    assert document["specVersion"] == "1.5"
    component = document["metadata"]["component"]
    assert component["name"] == "precono"
    assert component["purl"].endswith("@0.3.0")
    assert document["components"] == []
    assert document["dependencies"][0]["ref"] == component["bom-ref"]
