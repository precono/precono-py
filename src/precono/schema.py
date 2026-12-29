"""Loads the Precono JSON Schema files bundled with the package or from the precono-schema submodule."""

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

SCHEMA_DIR_ENV = "PRECONO_SCHEMA_DIR"

SCHEMA_FILES = {
    "diagnostic": "diagnostic.schema.json",
    "location": "location.schema.json",
    "channel": "channel.schema.json",
    "log_event": "log_event.schema.json",
    "diagnostics": "diagnostics.schema.json",
    "provenance": "provenance.schema.json",
    "stream_envelope": "stream_envelope.schema.json",
    "policy": "policy.schema.json",
    "profile": "profile.schema.json",
}

_REF_FILES = {filename: name for name, filename in SCHEMA_FILES.items()}

_DOCUMENTS: Optional[Dict[str, Any]] = None
_ENUMS: Optional[Dict[str, Any]] = None


def schema_dir() -> Path:
    override = os.environ.get(SCHEMA_DIR_ENV)
    if override:
        return Path(override)
    packaged = Path(__file__).resolve().parent / "_schema"
    if packaged.is_dir():
        return packaged
    return Path(__file__).resolve().parents[2] / "precono-schema" / "schema"


def _load(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def documents() -> Dict[str, Any]:
    global _DOCUMENTS
    if _DOCUMENTS is None:
        base = schema_dir()
        _DOCUMENTS = {name: _load(base / filename) for name, filename in SCHEMA_FILES.items()}
    return _DOCUMENTS


def document_for(target: str) -> Any:
    try:
        return documents()[target]
    except KeyError:
        raise ValueError("unknown Precono target: {!r}".format(target))


def resolve_ref(ref: str) -> Any:
    name = _REF_FILES.get(ref)
    if name is None:
        raise ValueError("unknown Precono schema reference: {!r}".format(ref))
    return documents()[name]


def enums_document() -> Dict[str, Any]:
    global _ENUMS
    if _ENUMS is None:
        _ENUMS = _load(schema_dir() / "enums.json")
    return _ENUMS


def schema_version() -> str:
    return enums_document()["schema_version"]


def enum_values(name: str) -> Tuple[str, ...]:
    return tuple(enums_document()["enums"][name]["values"])
