"""A telemetry event emitted on a Precono channel."""

import json
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Union

from . import jsonl
from .exceptions import PreconoValidationError
from .validation import validate
from .validation_error import ValidationError
from .version import SCHEMA_VERSION

_KNOWN_KEYS = (
    "schema_version",
    "timestamp",
    "channel",
    "level",
    "message",
    "attributes",
    "correlation_id",
    "classification",
    "@context",
    "@type",
    "@id",
    "unmapped",
)


@dataclass(frozen=True)
class LogEvent:
    timestamp: str
    channel: str
    level: str
    schema_version: str = SCHEMA_VERSION
    message: Optional[str] = None
    attributes: Optional[Dict[str, Any]] = None
    correlation_id: Optional[str] = None
    classification: Optional[str] = None
    jsonld_context: Optional[Any] = None
    jsonld_type: Optional[Any] = None
    jsonld_id: Optional[str] = None
    unmapped: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "LogEvent":
        payload = dict(data)
        errors = validate("log_event", payload)
        if errors:
            raise PreconoValidationError(errors)

        unmapped = {
            key: value for key, value in payload.items() if key not in _KNOWN_KEYS
        }
        if isinstance(payload.get("unmapped"), dict):
            unmapped.update(payload["unmapped"])

        return cls(
            timestamp=payload["timestamp"],
            channel=payload["channel"],
            level=payload["level"],
            schema_version=payload.get("schema_version", SCHEMA_VERSION),
            message=payload.get("message"),
            attributes=(
                dict(payload["attributes"]) if "attributes" in payload else None
            ),
            correlation_id=payload.get("correlation_id"),
            classification=payload.get("classification"),
            jsonld_context=payload.get("@context"),
            jsonld_type=payload.get("@type"),
            jsonld_id=payload.get("@id"),
            unmapped=unmapped,
        )

    @classmethod
    def from_json(cls, payload: str) -> "LogEvent":
        parsed = json.loads(payload)
        if not isinstance(parsed, dict):
            raise PreconoValidationError([ValidationError("", "type")])
        return cls.from_dict(parsed)

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "schema_version": self.schema_version,
            "timestamp": self.timestamp,
            "channel": self.channel,
            "level": self.level,
        }
        if self.message is not None:
            out["message"] = self.message
        if self.attributes is not None:
            out["attributes"] = dict(self.attributes)
        if self.correlation_id is not None:
            out["correlation_id"] = self.correlation_id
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

    @classmethod
    def to_jsonl(
        cls,
        events: Union[
            "LogEvent",
            Mapping[str, Any],
            Iterable[Union["LogEvent", Mapping[str, Any]]],
        ],
    ) -> str:
        """Serialize a LogEvent, a mapping, or an iterable of LogEvent / mappings
        as newline-delimited canonical JSON: one event per LF-terminated line."""
        if isinstance(events, (LogEvent, Mapping)):
            items: List[Union[LogEvent, Mapping[str, Any]]] = [events]
        else:
            items = list(events)
        models = [
            item if isinstance(item, LogEvent) else LogEvent.from_dict(item)
            for item in items
        ]
        return jsonl.encode(models)

    @classmethod
    def from_jsonl(cls, payload: str) -> List["LogEvent"]:
        """Parse newline-delimited log events. Blank lines are ignored; each line
        is parsed with LogEvent.from_json semantics."""
        return jsonl.decode(payload, cls.from_json)
