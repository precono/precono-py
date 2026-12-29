"""A declared logging/telemetry channel."""

import json
from dataclasses import dataclass, field
from typing import Any, Dict, Mapping, Optional

from .exceptions import PreconoValidationError
from .validation import validate
from .validation_error import ValidationError
from .version import SCHEMA_VERSION

_KNOWN_KEYS = (
    "schema_version",
    "name",
    "level",
    "source",
    "description",
    "classification",
    "@context",
    "@type",
    "@id",
    "unmapped",
)


@dataclass(frozen=True)
class Channel:
    name: str
    level: str
    source: str
    schema_version: str = SCHEMA_VERSION
    description: Optional[str] = None
    classification: Optional[str] = None
    jsonld_context: Optional[Any] = None
    jsonld_type: Optional[Any] = None
    jsonld_id: Optional[str] = None
    unmapped: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Channel":
        payload = dict(data)
        errors = validate("channel", payload)
        if errors:
            raise PreconoValidationError(errors)

        unmapped = {
            key: value for key, value in payload.items() if key not in _KNOWN_KEYS
        }
        if isinstance(payload.get("unmapped"), dict):
            unmapped.update(payload["unmapped"])

        return cls(
            name=payload["name"],
            level=payload["level"],
            source=payload["source"],
            schema_version=payload.get("schema_version", SCHEMA_VERSION),
            description=payload.get("description"),
            classification=payload.get("classification"),
            jsonld_context=payload.get("@context"),
            jsonld_type=payload.get("@type"),
            jsonld_id=payload.get("@id"),
            unmapped=unmapped,
        )

    @classmethod
    def from_json(cls, payload: str) -> "Channel":
        parsed = json.loads(payload)
        if not isinstance(parsed, dict):
            raise PreconoValidationError([ValidationError("", "type")])
        return cls.from_dict(parsed)

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "schema_version": self.schema_version,
            "name": self.name,
            "level": self.level,
            "source": self.source,
        }
        if self.description is not None:
            out["description"] = self.description
        if self.classification is not None:
            out["classification"] = self.classification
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
