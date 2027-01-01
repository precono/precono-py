"""Atheris fuzz target for Precono validation and canonical JSON.

Run locally on Linux (Atheris has no macOS/Windows build):

    pip install --require-hashes -r requirements/fuzz.txt
    python fuzz/fuzz_validate.py -max_total_time=60
"""

import json
import sys

import atheris

with atheris.instrument_imports():
    import precono

TARGETS = (
    "diagnostic",
    "location",
    "channel",
    "log_event",
    "diagnostics",
    "provenance",
    "stream_envelope",
    "policy",
    "profile",
)

PROFILES = [
    {
        "profile": "example",
        "source": "example",
        "code_prefixes": ["EXAMPLE_"],
        "codes": {"EXAMPLE_001": {"title": "Example"}},
        "extensions": {"example.note": {"type": "string"}},
    }
]


def _reject_constant(token):
    raise ValueError("non-finite JSON constant: {}".format(token))


def TestOneInput(data):
    try:
        value = json.loads(
            data.decode("utf-8"), parse_constant=_reject_constant
        )
    except (UnicodeDecodeError, ValueError, RecursionError):
        return

    for target in TARGETS:
        precono.validate(target, value)

    precono.validate_profile(value)
    for target in ("diagnostic", "location", "channel", "log_event"):
        precono.validate_with_registry(target, value, PROFILES, strict=True)

    try:
        canonical = precono.canonical_json(value)
    except (TypeError, ValueError, OverflowError):
        return
    parsed = json.loads(canonical)
    # JCS must be a fixed point: canonicalizing the canonical form is stable.
    assert precono.canonical_json(parsed) == canonical


def main():
    atheris.Setup(sys.argv, TestOneInput)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
