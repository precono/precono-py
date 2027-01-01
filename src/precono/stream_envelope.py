"""One record of a Precono JSONL stream wrapping a message."""

import copy
import json
from dataclasses import dataclass, field
from typing import Any, Dict, Mapping, Optional

from .channel import Channel
from .diagnostic import Diagnostic
from .diagnostics import Diagnostics
from .exceptions import PreconoValidationError
from .log_event import LogEvent
from .validation import detect_message_target, validate
from .validation_error import ValidationError
from .version import SCHEMA_VERSION

_KNOWN_KEYS = (
    "schema_version",
    "seq",
    "timestamp",
    "correlation_id",
    "process",
    "message",
    "@context",
    "@type",
    "@id",
    "unmapped",
)

_MESSAGE_MODELS: Dict[str, Any] = {
    "diagnostic": Diagnostic,
    "log_event": LogEvent,
    "channel": Channel,
    "diagnostics": Diagnostics,
}


def parse_message(data: Mapping[str, Any]) -> Any:
    """Parse a raw message mapping into its detected model type."""
    target = detect_message_target(data)
    if target is None:
        raise PreconoValidationError([ValidationError("/message", "type")])
    return _MESSAGE_MODELS[target].from_dict(data)


@dataclass(frozen=True)
class StreamEnvelope:
    message: Any
    schema_version: str = SCHEMA_VERSION
    seq: Optional[int] = None
    timestamp: Optional[str] = None
    correlation_id: Optional[str] = None
    process: Optional[Dict[str, Any]] = None
    jsonld_context: Optional[Any] = None
    jsonld_type: Optional[Any] = None
    jsonld_id: Optional[str] = None
    unmapped: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "StreamEnvelope":
        payload = dict(data)
        errors = validate("stream_envelope", payload)
        if errors:
            raise PreconoValidationError(errors)

        message = parse_message(payload["message"])
        unmapped = {
            key: value for key, value in payload.items() if key not in _KNOWN_KEYS
        }
        if isinstance(payload.get("unmapped"), dict):
            unmapped.update(payload["unmapped"])

        return cls(
            message=message,
            schema_version=payload.get("schema_version", SCHEMA_VERSION),
            seq=payload.get("seq"),
            timestamp=payload.get("timestamp"),
            correlation_id=payload.get("correlation_id"),
            process=(
                copy.deepcopy(payload["process"]) if "process" in payload else None
            ),
            jsonld_context=payload.get("@context"),
            jsonld_type=payload.get("@type"),
            jsonld_id=payload.get("@id"),
            unmapped=unmapped,
        )

    @classmethod
    def from_json(cls, payload: str) -> "StreamEnvelope":
        parsed = json.loads(payload)
        if not isinstance(parsed, dict):
            raise PreconoValidationError([ValidationError("", "type")])
        return cls.from_dict(parsed)

    def to_dict(self) -> Dict[str, Any]:
        message = (
            self.message.to_dict()
            if hasattr(self.message, "to_dict")
            else copy.deepcopy(self.message)
        )
        out: Dict[str, Any] = {
            "schema_version": self.schema_version,
        }
        if self.seq is not None:
            out["seq"] = self.seq
        if self.timestamp is not None:
            out["timestamp"] = self.timestamp
        if self.correlation_id is not None:
            out["correlation_id"] = self.correlation_id
        if self.process is not None:
            out["process"] = copy.deepcopy(self.process)
        out["message"] = message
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
