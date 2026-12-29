"""JSONL stream helpers and environment discovery."""

import re
from datetime import datetime, timezone
from typing import Any, Iterable, List, Mapping, Optional

from .canonical_json import canonical_json
from .stream_envelope import StreamEnvelope
from .version import SCHEMA_VERSION

_TRACEPARENT = re.compile(
    r"^00-([0-9a-fA-F]{32})-[0-9a-fA-F]{16}-[0-9a-fA-F]{2}$"
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _message_dict(message: Any) -> Any:
    if hasattr(message, "to_dict"):
        return message.to_dict()
    return message


def encode_stream(
    messages: Iterable[Any],
    process: Optional[Mapping[str, Any]] = None,
    correlation_id: Optional[str] = None,
    timestamp: Optional[str] = None,
    start_seq: int = 0,
) -> str:
    """Encode messages as LF-terminated canonical JSON stream envelopes."""
    stamp = timestamp if timestamp is not None else _utc_now()
    lines: List[str] = []
    for index, message in enumerate(messages):
        envelope: dict = {
            "schema_version": SCHEMA_VERSION,
            "seq": start_seq + index,
            "timestamp": stamp,
            "message": _message_dict(message),
        }
        if correlation_id is not None:
            envelope["correlation_id"] = correlation_id
        if process is not None:
            envelope["process"] = dict(process)
        model = StreamEnvelope.from_dict(envelope)
        lines.append(canonical_json(model.to_dict()) + "\n")
    return "".join(lines)


def decode_stream(jsonl: Any) -> List[StreamEnvelope]:
    """Decode JSONL text into parsed StreamEnvelope objects; blank lines are ignored."""
    envelopes: List[StreamEnvelope] = []
    for line in str(jsonl or "").splitlines():
        if not line.strip():
            continue
        envelopes.append(StreamEnvelope.from_json(line))
    return envelopes


def sink_from_env(env: Optional[Mapping[str, str]]) -> str:
    """Resolve the configured sink from the environment."""
    values = env or {}
    endpoint = values.get("PRECONO_ENDPOINT")
    if isinstance(endpoint, str) and endpoint:
        return endpoint
    sink = values.get("PRECONO_SINK")
    if isinstance(sink, str) and sink:
        return sink
    return "jsonl://stdout"


def correlation_id_from_env(env: Optional[Mapping[str, str]]) -> Optional[str]:
    """Resolve the correlation id from the environment (explicit or W3C traceparent)."""
    values = env or {}
    explicit = values.get("PRECONO_CORRELATION_ID")
    if isinstance(explicit, str) and explicit:
        return explicit
    traceparent = values.get("TRACEPARENT")
    if isinstance(traceparent, str):
        match = _TRACEPARENT.match(traceparent)
        if match is not None:
            return match.group(1)
    return None
