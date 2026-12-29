"""Loads the Precono JSON Schema files bundled with the package or from the precono-schema submodule."""

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCHEMA_DIR_ENV = "PRECONO_SCHEMA_DIR"
MANIFEST_FILE = "manifest.json"
ENUMS_TARGET = "enums"
DICTIONARY_DATA_TARGET = "dictionary_data"
MANIFEST_TARGET = "manifest"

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
_MANIFEST: Optional[Dict[str, Any]] = None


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


def manifest_path() -> Path:
    """Location of the schema manifest (bundled alongside the schema or in the submodule)."""
    base = schema_dir()
    packaged = base / MANIFEST_FILE
    if packaged.is_file():
        return packaged
    return base.parent / MANIFEST_FILE


def manifest() -> Dict[str, Any]:
    global _MANIFEST
    if _MANIFEST is None:
        _MANIFEST = _load(manifest_path())
    return _MANIFEST


def _resolve_manifest_path(relative: str) -> Path:
    candidate = manifest_path().parent / relative
    if candidate.is_file():
        return candidate
    # In an installed wheel the schema files sit flat in ``_schema`` while the
    # manifest keeps its repository-relative paths (``schema/<file>``).
    flat = schema_dir() / Path(relative).name
    if flat.is_file():
        return flat
    return candidate


def schema_target_names() -> List[str]:
    """Names accepted by ``precono schema NAME`` in manifest order."""
    names = list(manifest().get("schemas") or {})
    for target in (ENUMS_TARGET, DICTIONARY_DATA_TARGET, MANIFEST_TARGET):
        if target not in names:
            names.append(target)
    return names


def schema_target_path(target: str) -> Path:
    if target == MANIFEST_TARGET:
        return manifest_path()
    vocabulary = manifest().get("vocabulary") or {}
    if target == ENUMS_TARGET:
        return _resolve_manifest_path(
            vocabulary.get("enums", "schema/enums.json")
        )
    if target == DICTIONARY_DATA_TARGET:
        return _resolve_manifest_path(
            vocabulary.get("dictionary", "schema/dictionary.json")
        )
    relative = (manifest().get("schemas") or {}).get(target)
    if isinstance(relative, str):
        return _resolve_manifest_path(relative)
    raise ValueError("unknown Precono schema target: {!r}".format(target))


def schema_target_text(target: str) -> str:
    return schema_target_path(target).read_text(encoding="utf-8")


def enums_document() -> Dict[str, Any]:
    global _ENUMS
    if _ENUMS is None:
        _ENUMS = _load(schema_dir() / "enums.json")
    return _ENUMS


def schema_version() -> str:
    return enums_document()["schema_version"]


def enum_values(name: str) -> Tuple[str, ...]:
    return tuple(enums_document()["enums"][name]["values"])
