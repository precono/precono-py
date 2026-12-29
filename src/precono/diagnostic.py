"""The Diagnostic message: an error, warning, info or hint emitted as API data."""

import copy
import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional

from .exceptions import PreconoValidationError
from .location import Location
from .related import RelatedDiagnostic
from .validation import validate
from .validation_error import ValidationError
from .version import SCHEMA_VERSION

KNOWN_KEYS = (
    "schema_version",
    "code",
    "severity",
    "message",
    "source",
    "status",
    "classification",
    "location",
    "notes",
    "related",
    "fix",
    "correlation_id",
    "metadata",
    "@context",
    "@type",
    "@id",
    "unmapped",
)


@dataclass(frozen=True)
class Diagnostic:
    code: str
    severity: str
    message: str
    source: str
    schema_version: str = SCHEMA_VERSION
    status: Optional[str] = None
    classification: Optional[str] = None
    location: Optional[Location] = None
    notes: Optional[List[str]] = None
    related: Optional[List[RelatedDiagnostic]] = None
    fix: Optional[Dict[str, Any]] = None
    correlation_id: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    jsonld_context: Optional[Any] = None
    jsonld_type: Optional[Any] = None
    jsonld_id: Optional[str] = None
    unmapped: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Diagnostic":
        payload = dict(data)
        errors = validate("diagnostic", payload)
        if errors:
            raise PreconoValidationError(errors)

        location = (
            Location.from_dict(payload["location"]) if "location" in payload else None
        )
        related = (
            [RelatedDiagnostic.from_dict(item) for item in payload["related"]]
            if "related" in payload
            else None
        )
        unmapped = {
            key: value for key, value in payload.items() if key not in KNOWN_KEYS
        }
        if isinstance(payload.get("unmapped"), dict):
            unmapped.update(payload["unmapped"])

        return cls(
            code=payload["code"],
            severity=payload["severity"],
            message=payload["message"],
            source=payload["source"],
            schema_version=payload.get("schema_version", SCHEMA_VERSION),
            status=payload.get("status"),
            classification=payload.get("classification"),
            location=location,
            notes=list(payload["notes"]) if "notes" in payload else None,
            related=related,
            fix=copy.deepcopy(payload["fix"]) if "fix" in payload else None,
            correlation_id=payload.get("correlation_id"),
            metadata=dict(payload["metadata"]) if "metadata" in payload else None,
            jsonld_context=payload.get("@context"),
            jsonld_type=payload.get("@type"),
            jsonld_id=payload.get("@id"),
            unmapped=unmapped,
        )

    @classmethod
    def from_json(cls, payload: str) -> "Diagnostic":
        parsed = json.loads(payload)
        if not isinstance(parsed, dict):
            raise PreconoValidationError([ValidationError("", "type")])
        return cls.from_dict(parsed)

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "schema_version": self.schema_version,
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "source": self.source,
        }
        if self.status is not None:
            out["status"] = self.status
        if self.classification is not None:
            out["classification"] = self.classification
        if self.location is not None:
            out["location"] = self.location.to_dict()
        if self.notes is not None:
            out["notes"] = list(self.notes)
        if self.related is not None:
            out["related"] = [item.to_dict() for item in self.related]
        if self.fix is not None:
            out["fix"] = copy.deepcopy(self.fix)
        if self.correlation_id is not None:
            out["correlation_id"] = self.correlation_id
        if self.metadata is not None:
            out["metadata"] = dict(self.metadata)
        if self.jsonld_context is not None:
            out["@context"] = self.jsonld_context
        if self.jsonld_type is not None:
            out["@type"] = self.jsonld_type
        if self.jsonld_id is not None:
            out["@id"] = self.jsonld_id
        for key, value in self.unmapped.items():
            if key not in KNOWN_KEYS:
                out[key] = value
        return out

    def to_json(self) -> str:
        return json.dumps(self.to_dict())
