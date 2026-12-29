"""An abstract, platform-neutral locator for a diagnostic or event."""

import json
from dataclasses import dataclass, field
from typing import Any, Dict, Mapping, Optional

from .exceptions import PreconoValidationError
from .range import Range
from .validation import validate

_KNOWN_KEYS = (
    "artifact",
    "range",
    "pointer",
    "pointer_scheme",
    "symbol",
    "context",
    "@context",
    "@type",
    "@id",
    "unmapped",
)


@dataclass(frozen=True)
class Location:
    artifact: Optional[str] = None
    range: Optional[Range] = None
    pointer: Optional[str] = None
    pointer_scheme: Optional[str] = None
    symbol: Optional[str] = None
    context: Optional[str] = None
    jsonld_context: Optional[Any] = None
    jsonld_type: Optional[Any] = None
    jsonld_id: Optional[str] = None
    unmapped: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Location":
        payload = dict(data)
        errors = validate("location", payload)
        if errors:
            raise PreconoValidationError(errors)

        range_value = (
            Range.from_dict(payload["range"]) if "range" in payload else None
        )
        unmapped = {
            key: value for key, value in payload.items() if key not in _KNOWN_KEYS
        }
        if isinstance(payload.get("unmapped"), dict):
            unmapped.update(payload["unmapped"])

        return cls(
            artifact=payload.get("artifact"),
            range=range_value,
            pointer=payload.get("pointer"),
            pointer_scheme=payload.get("pointer_scheme"),
            symbol=payload.get("symbol"),
            context=payload.get("context"),
            jsonld_context=payload.get("@context"),
            jsonld_type=payload.get("@type"),
            jsonld_id=payload.get("@id"),
            unmapped=unmapped,
        )

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        if self.artifact is not None:
            out["artifact"] = self.artifact
        if self.range is not None:
            out["range"] = self.range.to_dict()
        if self.pointer is not None:
            out["pointer"] = self.pointer
        if self.pointer_scheme is not None:
            out["pointer_scheme"] = self.pointer_scheme
        if self.symbol is not None:
            out["symbol"] = self.symbol
        if self.context is not None:
            out["context"] = self.context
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
