#!/usr/bin/env python3
"""Generate a deterministic CycloneDX 1.5 SBOM for the precono Python package."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def main() -> int:
    if len(sys.argv) != 4:
        print(
            "usage: generate_sbom.py <pyproject.toml> <version.py> <output.json>",
            file=sys.stderr,
        )
        return 2
    pyproject = Path(sys.argv[1]).read_text(encoding="utf-8")
    version_file = Path(sys.argv[2]).read_text(encoding="utf-8")
    name_match = re.search(r'^name\s*=\s*"([^"]+)"', pyproject, re.M)
    version_match = re.search(
        r'^VERSION\s*=\s*"([^"]+)"', version_file, re.M
    )
    license_match = re.search(r'^license\s*=\s*(?:\{\s*text\s*=\s*)?"([^"]+)"', pyproject, re.M)
    if not name_match or not version_match:
        print("error: could not read package name or version", file=sys.stderr)
        return 1
    name = name_match.group(1)
    version = version_match.group(1)
    purl = "pkg:pypi/{}@{}".format(name, version)
    component = {
        "type": "application",
        "bom-ref": purl,
        "name": name,
        "version": version,
        "purl": purl,
    }
    if license_match:
        component["licenses"] = [{"license": {"id": license_match.group(1)}}]
    document = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {
            "tools": {
                "components": [
                    {
                        "type": "application",
                        "name": "precono-sbom-generator",
                        "version": "1.0.0",
                    }
                ]
            },
            "component": component,
        },
        "components": [],
        "dependencies": [{"ref": purl, "dependsOn": []}],
    }
    Path(sys.argv[3]).write_text(
        json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print("wrote {} ({})".format(sys.argv[3], purl))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
