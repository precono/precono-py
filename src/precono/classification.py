"""Data classification label resolution, redaction and sink restriction."""

import copy
from dataclasses import dataclass, replace
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, cast

from .channel import Channel
from .diagnostic import Diagnostic
from .diagnostics import Diagnostics
from .enums import CLASSIFICATIONS
from .log_event import LogEvent

REDACTED = "[redacted]"


def classification_rank(label: Optional[str]) -> int:
    """Restrictiveness rank of a classification label (public = 0 .. secret = 3)."""
    if label is None:
        return 0
    try:
        return CLASSIFICATIONS.index(label)
    except ValueError:
        raise ValueError("unknown classification label: {!r}".format(label))


def most_restrictive_classification(*labels: Any) -> Optional[str]:
    """Resolve the most restrictive label among ``labels`` (None entries ignored)."""
    values: Sequence[Any]
    if len(labels) == 1 and isinstance(labels[0], (list, tuple, set, frozenset)):
        values = list(labels[0])
    else:
        values = labels
    result: Optional[str] = None
    for label in values:
        if label is None:
            continue
        rank = classification_rank(label)
        if result is None or rank > classification_rank(result):
            result = label
    return result


resolve_classification = most_restrictive_classification


def _profile_list(profiles: Any) -> List[Mapping[str, Any]]:
    if profiles is None:
        return []
    if isinstance(profiles, Mapping):
        return [profiles]
    return [profile for profile in profiles if isinstance(profile, Mapping)]


def _extension_classifications(profiles: Any) -> Dict[str, str]:
    labels: Dict[str, str] = {}
    for profile in _profile_list(profiles):
        extensions = profile.get("extensions")
        if isinstance(extensions, Mapping):
            for key, declaration in extensions.items():
                if (
                    isinstance(declaration, Mapping)
                    and declaration.get("classification") is not None
                ):
                    labels[key] = declaration["classification"]
    return labels


def _channel_classifications(profiles: Any) -> Dict[str, str]:
    labels: Dict[str, str] = {}
    for profile in _profile_list(profiles):
        channels = profile.get("channels")
        if isinstance(channels, list):
            for channel in channels:
                if (
                    isinstance(channel, Mapping)
                    and isinstance(channel.get("name"), str)
                    and channel.get("classification") is not None
                ):
                    labels[channel["name"]] = channel["classification"]
    return labels


def _message_dict(message: Any) -> Mapping[str, Any]:
    if hasattr(message, "to_dict"):
        return message.to_dict()
    if isinstance(message, Mapping):
        return message
    raise TypeError("expected a message mapping or model")


def effective_classification(message: Any, profiles: Any = ()) -> str:
    """Resolve the most restrictive classification label in scope for a message."""
    data = _message_dict(message)
    labels: List[str] = []
    if data.get("classification") is not None:
        labels.append(data["classification"])
    extensions = _extension_classifications(profiles)
    for container in ("metadata", "attributes"):
        values = data.get(container)
        if isinstance(values, Mapping):
            for key in values:
                if key in extensions:
                    labels.append(extensions[key])
    location = data.get("location")
    if isinstance(location, Mapping):
        for key in location:
            if key in extensions:
                labels.append(extensions[key])
    channel_name = data.get("channel")
    if isinstance(channel_name, str):
        channel_labels = _channel_classifications(profiles)
        if channel_name in channel_labels:
            labels.append(channel_labels[channel_name])
    resolved = most_restrictive_classification(*labels)
    return resolved if resolved is not None else "public"


def redact_value(value: Any, classification: Optional[str], max_label: str) -> Any:
    """Replace ``value`` with '[redacted]' when its label exceeds ``max_label``."""
    if classification is None:
        return value
    if classification_rank(classification) > classification_rank(max_label):
        return REDACTED
    return value


def redact_fields(
    record: Mapping[str, Any],
    field_labels: Mapping[str, Optional[str]],
    max_label: str,
) -> Dict[str, Any]:
    """Copy a record, redacting top-level fields whose label exceeds ``max_label``."""
    out = copy.deepcopy(dict(record))
    for key, label in field_labels.items():
        if key in out:
            out[key] = redact_value(out[key], label, max_label)
    return out


def _redact_core_content(record: Dict[str, Any]) -> None:
    if isinstance(record.get("message"), str):
        record["message"] = REDACTED
    if isinstance(record.get("notes"), list):
        record["notes"] = [REDACTED for _ in record["notes"]]
    if isinstance(record.get("metadata"), Mapping):
        record["metadata"] = {key: REDACTED for key in record["metadata"]}
    if isinstance(record.get("attributes"), Mapping):
        record["attributes"] = {key: REDACTED for key in record["attributes"]}
    if isinstance(record.get("description"), str):
        record["description"] = REDACTED
    location = record.get("location")
    if isinstance(location, Mapping):
        location_dict = cast(Dict[str, Any], location)
        if isinstance(location_dict.get("context"), str):
            location_dict["context"] = REDACTED
        known = {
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
        }
        for key in list(location_dict.keys()):
            if key not in known:
                location_dict[key] = REDACTED
    fix = record.get("fix")
    if isinstance(fix, Mapping):
        fix_dict = cast(Dict[str, Any], fix)
        if isinstance(fix_dict.get("rationale"), str):
            fix_dict["rationale"] = REDACTED
        for edit in fix_dict.get("edits") or []:
            if (
                isinstance(edit, Mapping)
                and isinstance(edit.get("replacement"), str)
            ):
                cast(Dict[str, Any], edit)["replacement"] = REDACTED


def _redact_data(
    record: Dict[str, Any], max_label: str, profiles: Any
) -> Dict[str, Any]:
    if isinstance(record.get("diagnostics"), list):
        record["diagnostics"] = [
            _redact_data(cast(Dict[str, Any], item), max_label, profiles)
            if isinstance(item, Mapping)
            else item
            for item in record["diagnostics"]
        ]
        return record
    extensions = _extension_classifications(profiles)
    own_label = record.get("classification")
    if own_label is not None and classification_rank(own_label) > classification_rank(
        max_label
    ):
        _redact_core_content(record)
    for container in ("metadata", "attributes"):
        values = record.get(container)
        if isinstance(values, Mapping):
            values_dict = cast(Dict[str, Any], values)
            for key in list(values_dict.keys()):
                label = extensions.get(key)
                if label is not None and classification_rank(
                    label
                ) > classification_rank(max_label):
                    values_dict[key] = REDACTED
    location = record.get("location")
    if isinstance(location, Mapping):
        location_dict = cast(Dict[str, Any], location)
        for key in list(location_dict.keys()):
            label = extensions.get(key)
            if label is not None and classification_rank(
                label
            ) > classification_rank(max_label):
                location_dict[key] = REDACTED
    return record


def redact_message(
    message: Any, max_label: str, profiles: Any = ()
) -> Any:
    """Redact message content whose classification exceeds ``max_label``.

    Messages (or classified extension values) above the maximum label have their
    content replaced with ``'[redacted]'``. Models are returned as new model
    instances; mappings are returned as new dictionaries.
    """
    classification_rank(max_label)
    if isinstance(message, Diagnostics):
        return replace(
            message,
            diagnostics=[
                redact_message(item, max_label, profiles)
                for item in message.diagnostics
            ],
        )
    if isinstance(message, Diagnostic):
        data = _redact_data(copy.deepcopy(message.to_dict()), max_label, profiles)
        return Diagnostic.from_dict(data)
    if isinstance(message, Channel):
        data = _redact_data(copy.deepcopy(message.to_dict()), max_label, profiles)
        return Channel.from_dict(data)
    if isinstance(message, LogEvent):
        data = _redact_data(copy.deepcopy(message.to_dict()), max_label, profiles)
        return LogEvent.from_dict(data)
    if isinstance(message, Mapping):
        return _redact_data(copy.deepcopy(dict(message)), max_label, profiles)
    raise TypeError("unsupported message value: {!r}".format(type(message)))


def restrict_for_sink(
    message: Any, max_label: str, profiles: Any = ()
) -> Any:
    """Redact a message to the maximum classification label a sink accepts."""
    return redact_message(message, max_label, profiles)


def restrict_sinks(
    sinks: Iterable[str],
    message: Any,
    sink_limits: Mapping[str, str],
    profiles: Any = (),
    default_max: str = "public",
) -> List[str]:
    """Filter sinks to those whose classification limit permits ``message``."""
    effective = effective_classification(message, profiles)
    allowed: List[str] = []
    for sink in sinks:
        limit = sink_limits.get(sink, default_max)
        if classification_rank(effective) <= classification_rank(limit):
            allowed.append(sink)
    return allowed


@dataclass(frozen=True)
class SinkPolicy:
    max_classification: str = "public"

    def allows(self, message: Any, profiles: Any = ()) -> bool:
        effective = effective_classification(message, profiles)
        return classification_rank(effective) <= classification_rank(
            self.max_classification
        )

    def restrict(self, message: Any, profiles: Any = ()) -> Any:
        return restrict_for_sink(message, self.max_classification, profiles)
