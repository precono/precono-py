"""A collection of Diagnostic messages exchanged as one payload."""

import copy
import json
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Union

from . import jsonl
from .diagnostic import Diagnostic
from .exceptions import PreconoValidationError
from .validation import validate
from .validation_error import ValidationError
from .version import SCHEMA_VERSION

_KNOWN_KEYS = (
    "schema_version",
    "diagnostics",
    "provenance",
    "@context",
    "@type",
    "@id",
    "unmapped",
)


@dataclass(frozen=True)
class Diagnostics:
    diagnostics: List[Diagnostic]
    schema_version: str = SCHEMA_VERSION
    provenance: Optional[Dict[str, Any]] = None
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
            provenance=(
                copy.deepcopy(payload["provenance"])
                if "provenance" in payload
                else None
            ),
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
        if self.provenance is not None:
            out["provenance"] = copy.deepcopy(self.provenance)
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

    @classmethod
    def to_jsonl(
        cls,
        value: Union[
            "Diagnostics",
            Diagnostic,
            Mapping[str, Any],
            Iterable[Union[Diagnostic, Mapping[str, Any]]],
        ],
    ) -> str:
        """Serialize a Diagnostics collection, a single Diagnostic (or mapping), or
        an iterable of Diagnostic / mappings as newline-delimited canonical JSON:
        one diagnostic per LF-terminated line."""
        if isinstance(value, Diagnostics):
            items: List[Union[Diagnostic, Mapping[str, Any]]] = list(value.diagnostics)
        elif isinstance(value, (Diagnostic, Mapping)):
            items = [value]
        else:
            items = list(value)
        diagnostics = [
            item if isinstance(item, Diagnostic) else Diagnostic.from_dict(item)
            for item in items
        ]
        return jsonl.encode(diagnostics)

    @classmethod
    def from_jsonl(cls, payload: str) -> List[Diagnostic]:
        """Parse newline-delimited diagnostics. Blank lines are ignored; each line
        is parsed with Diagnostic.from_json semantics."""
        return jsonl.decode(payload, Diagnostic.from_json)
