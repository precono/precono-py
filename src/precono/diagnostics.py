"""A collection of Diagnostic messages exchanged as one payload."""

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional

from .diagnostic import Diagnostic
from .exceptions import PreconoValidationError
from .validation import validate
from .validation_error import ValidationError
from .version import SCHEMA_VERSION

_KNOWN_KEYS = (
    "schema_version",
    "diagnostics",
    "@context",
    "@type",
    "@id",
    "unmapped",
)


@dataclass(frozen=True)
class Diagnostics:
    diagnostics: List[Diagnostic]
    schema_version: str = SCHEMA_VERSION
    jsonld_context: Optional[Any] = None
    jsonld_type: Optional[Any] = None
    jsonld_id: Optional[str] = None
    unmapped: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Diagnostics":
        payload = dict(data)
        errors = validate("diagnostics", payload)
        if errors:
            raise PreconoValidationError(errors)

        items = [Diagnostic.from_dict(item) for item in payload["diagnostics"]]
        unmapped = {
            key: value for key, value in payload.items() if key not in _KNOWN_KEYS
        }
        if isinstance(payload.get("unmapped"), dict):
            unmapped.update(payload["unmapped"])

        return cls(
            diagnostics=items,
            schema_version=payload.get("schema_version", SCHEMA_VERSION),
            jsonld_context=payload.get("@context"),
            jsonld_type=payload.get("@type"),
            jsonld_id=payload.get("@id"),
            unmapped=unmapped,
        )

    @classmethod
    def from_json(cls, payload: str) -> "Diagnostics":
        parsed = json.loads(payload)
        if not isinstance(parsed, dict):
            raise PreconoValidationError([ValidationError("", "type")])
        return cls.from_dict(parsed)

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "schema_version": self.schema_version,
            "diagnostics": [item.to_dict() for item in self.diagnostics],
        }
        if self.jsonld_context is not None:
            out["@context"] = self.jsonld_context
        if self.jsonld_type is not None:
            out["@type"] = self.jsonld_type
        if self.jsonld_id is not None:
            out["@id"] = self.jsonld_id
        for key, value in self.unmapped.items():
            if key not in _KNOWN_KEYS:
                out[key] = value
        return out

    def to_json(self) -> str:
        return json.dumps(self.to_dict())
