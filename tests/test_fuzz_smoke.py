"""Deterministic malformed-input smoke tests (no external fuzzing tools)."""

import json
import random

import pytest

from precono import PreconoValidationError
from precono.channel import Channel
from precono.diagnostic import Diagnostic
from precono.diagnostics import Diagnostics
from precono.log_event import LogEvent
from precono.policy import parse_filter, parse_policy, parse_routing
from precono.stream import decode_stream
from precono.validation import validate

SEED = 20261230
ALPHABET = "abcXYZ 0123_-.:/é😀\"\\\n\t\x01"


def _rand_str(r, max_len=10):
    return "".join(r.choice(ALPHABET) for _ in range(r.randint(0, max_len)))


def random_json(r, depth=0):
    if depth > 5:
        return r.choice([None, True, False, 0, -1, 1.5, 1e21, _rand_str(r)])
    kind = r.randint(0, 6)
    if kind == 0:
        return {_rand_str(r): random_json(r, depth + 1) for _ in range(r.randint(0, 4))}
    if kind == 1:
        return [random_json(r, depth + 1) for _ in range(r.randint(0, 4))]
    if kind == 2:
        return r.choice([0, -0.0, 1, -1, 1.5, 1e21, 1e-7, 2**53])
    if kind == 3:
        return r.choice([None, True, False])
    return _rand_str(r)


TARGETS = [
    "diagnostic",
    "location",
    "channel",
    "log_event",
    "diagnostics",
    "provenance",
    "stream_envelope",
    "policy",
]


def test_validate_never_raises_on_random_json():
    r = random.Random(SEED)
    for _ in range(150):
        value = random_json(r)
        target = r.choice(TARGETS)
        errors = validate(target, value)
        assert isinstance(errors, list)
        for error in errors:
            assert isinstance(error.pointer, str)
            assert isinstance(error.keyword, str)


def test_models_raise_only_validation_errors_on_random_json():
    r = random.Random(SEED + 1)
    for _ in range(150):
        value = random_json(r)
        if not isinstance(value, dict):
            continue
        for model in (Diagnostic, Channel, LogEvent, Diagnostics):
            try:
                model.from_dict(value)
            except PreconoValidationError:
                pass


def test_deeply_nested_input_is_handled():
    value = {"diagnostics": []}
    node = value
    for _ in range(30):
        child = {}
        node["x"] = child
        node = child
    errors = validate("diagnostics", value)
    assert isinstance(errors, list)


def test_decode_stream_rejects_garbage_without_crashing():
    r = random.Random(SEED + 2)
    for _ in range(60):
        text = _rand_str(r, 30)
        try:
            decode_stream(text)
        except (PreconoValidationError, ValueError, SyntaxError):
            pass


def test_policy_parsers_raise_only_validation_errors():
    r = random.Random(SEED + 3)
    for _ in range(80):
        text = _rand_str(r, 16)
        for parser in (parse_filter, parse_routing):
            try:
                parser(text)
            except PreconoValidationError:
                pass
        try:
            parse_policy(random_json(r))
        except PreconoValidationError:
            pass


def test_valid_random_diagnostics_roundtrip_idempotently():
    r = random.Random(SEED + 4)
    for _ in range(50):
        document = {
            "code": "ACME_" + "".join(r.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ_") for _ in range(6)),
            "severity": r.choice(["error", "warning", "info", "hint"]),
            "message": _rand_str(r, 20),
            "source": "acme",
        }
        if r.random() < 0.5:
            document["message_text"] = _rand_str(r, 8)
        parsed = Diagnostic.from_dict(document)
        serialized = parsed.to_dict()
        assert serialized == json.loads(json.dumps(serialized))
        assert Diagnostic.from_dict(serialized).to_dict() == serialized


def test_property_invariants_on_random_documents():
    from precono import apply_fixes, canonical_json, migrate

    r = random.Random(SEED + 5)
    sources = {"a.txt": "hello 😀 world"}
    for _ in range(80):
        value = random_json(r)
        for target in TARGETS:
            assert isinstance(validate(target, value), list)
        canonical = canonical_json(value)
        assert canonical_json(json.loads(canonical)) == canonical
        migrated = migrate(value)
        assert migrate(migrated) == migrated
        items = value if isinstance(value, list) else [value]
        diagnostics = [item for item in items if isinstance(item, dict)]
        result = apply_fixes(sources, diagnostics, True)
        assert set(result) == {"sources", "applied", "skipped"}
        expected = 0
        for diagnostic in diagnostics:
            if isinstance(diagnostic, dict) and isinstance(diagnostic.get("fix"), dict):
                edits = diagnostic["fix"].get("edits")
                if isinstance(edits, list):
                    expected += len(edits)
        assert result["applied"] + result["skipped"] <= expected
