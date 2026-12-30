"""Schema migration of legacy 0.1 / 0.2 documents to the current schema."""

import copy
import re
from typing import Any, Dict, Mapping

from .version import SCHEMA_VERSION

_OLD_SCHEMA_RE = re.compile(r"^0\.[12]\.[0-9]+$")
_EXTENSION_KEY_RE = re.compile(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")

_LEGACY_KEYS = ("document", "element_id", "line", "column", "span")
_LOCATION_ATTRIBUTES = frozenset(
    {
        "artifact",
        "range",
        "pointer",
        "pointer_scheme",
        "symbol",
        "context",
        "unmapped",
        "@context",
        "@type",
        "@id",
        "document",
        "element_id",
        "line",
        "column",
        "span",
    }
)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_root_location(value: Any) -> bool:
    if not isinstance(value, Mapping):
        return False
    if not any(key in value for key in _LEGACY_KEYS):
        return False
    for key in value:
        if not isinstance(key, str):
            return False
        if key in _LOCATION_ATTRIBUTES:
            continue
        if _EXTENSION_KEY_RE.match(key):
            continue
        return False
    return True


def _legacy_range(location: Mapping[str, Any]) -> Any:
    span = location.get("span")
    if (
        "span" in location
        and isinstance(span, Mapping)
        and _is_int(span.get("start"))
        and _is_int(span.get("end"))
    ):
        return {
            "start": {"offset": span["start"]},
            "end": {"offset": span["end"]},
        }
    position: Dict[str, Any] = {}
    if "line" in location and _is_int(location.get("line")):
        position["line"] = location["line"]
    if "column" in location and _is_int(location.get("column")):
        position["column"] = location["column"]
    if position:
        return {"start": dict(position), "end": dict(position)}
    return None


def _migrate_location(location: Mapping[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        key: value for key, value in location.items() if key not in _LEGACY_KEYS
    }
    if "document" in location and "artifact" not in location:
        out["artifact"] = location["document"]
    if "element_id" in location and "pointer" not in location:
        out["pointer"] = location["element_id"]
        out["pointer_scheme"] = "element-id"
    if "range" not in location:
        rng = _legacy_range(location)
        if rng is not None:
            out["range"] = rng
    return out


def _walk(value: Any, *, treat_as_location: bool = False, is_root: bool = False) -> Any:
    if isinstance(value, Mapping):
        if treat_as_location or (is_root and _is_root_location(value)):
            working = _migrate_location(value)
        else:
            working = dict(value)
        out: Dict[str, Any] = {}
        for key, item in working.items():
            child_is_location = (
                isinstance(key, str) and key == "location" and isinstance(item, Mapping)
            )
            out[key] = _walk(item, treat_as_location=child_is_location)
        version = out.get("schema_version")
        if isinstance(version, str) and _OLD_SCHEMA_RE.match(version):
            out["schema_version"] = SCHEMA_VERSION
        return out
    if isinstance(value, list):
        return [_walk(item) for item in value]
    return copy.deepcopy(value)


def migrate(document: Any) -> Any:
    """Return a deep-copied document migrated to the current schema version."""
    return _walk(document, is_root=True)
