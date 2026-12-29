"""Portable Precono policy grammar and evaluation."""

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .canonical_json import canonical_json
from .exceptions import PreconoValidationError
from .validation import detect_message_target, validate
from .validation_error import ValidationError
from .version import SCHEMA_VERSION

_SELECTOR_SEGMENT = re.compile(r"^(\*|[A-Za-z_][A-Za-z0-9_]*)$")
_SINK = re.compile(r"^[a-z][a-z0-9+.-]*://")
_DATE_TIME = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})[Tt](\d{2}):(\d{2}):(\d{2})"
    r"(?:\.(\d+))?([Zz]|[+-]\d{2}:\d{2})$"
)

_LEVEL_ORDER = {
    "trace": 0,
    "debug": 1,
    "info": 2,
    "warn": 3,
    "error": 4,
    "fatal": 5,
}
_SEVERITY_ORDER = {"hint": 0, "info": 1, "warning": 2, "error": 3}
_SEVERITY_TO_LEVEL = {
    "hint": "debug",
    "info": "info",
    "warning": "warn",
    "error": "error",
}


@dataclass(frozen=True)
class FilterRule:
    selector: str
    level: str


@dataclass(frozen=True)
class RoutingRule:
    selector: str
    sink: str


def _validate_selector(selector: Any, pointer: str) -> str:
    if not isinstance(selector, str) or not selector:
        raise PreconoValidationError([ValidationError(pointer, "pattern")])
    segments = selector.split(".")
    if any(_SELECTOR_SEGMENT.match(segment) is None for segment in segments):
        raise PreconoValidationError([ValidationError(pointer, "pattern")])
    return selector


def _parse_filter_rules(expr: Any, pointer: str) -> List[FilterRule]:
    if not isinstance(expr, str) or not expr.strip():
        raise PreconoValidationError([ValidationError(pointer, "pattern")])
    rules: List[FilterRule] = []
    for raw in expr.split(","):
        part = raw.strip()
        if not part or "=" not in part:
            raise PreconoValidationError([ValidationError(pointer, "pattern")])
        selector, _, level = part.partition("=")
        selector = selector.strip()
        level = level.strip()
        _validate_selector(selector, pointer)
        if level not in _LEVEL_ORDER:
            raise PreconoValidationError([ValidationError(pointer, "enum")])
        rules.append(FilterRule(selector=selector, level=level))
    return rules


def _parse_routing_rules(expr: Any, pointer: str) -> List[RoutingRule]:
    if not isinstance(expr, str) or not expr.strip():
        raise PreconoValidationError([ValidationError(pointer, "pattern")])
    rules: List[RoutingRule] = []
    for raw in expr.split(","):
        part = raw.strip()
        if not part:
            raise PreconoValidationError([ValidationError(pointer, "pattern")])
        if "=>" in part:
            selector, _, sink = part.partition("=>")
        elif "=" in part:
            selector, _, sink = part.partition("=")
        else:
            raise PreconoValidationError([ValidationError(pointer, "pattern")])
        selector = selector.strip()
        sink = sink.strip()
        _validate_selector(selector, pointer)
        if not sink or _SINK.match(sink) is None:
            raise PreconoValidationError([ValidationError(pointer, "pattern")])
        rules.append(RoutingRule(selector=selector, sink=sink))
    return rules


def parse_filter(expr: str) -> List[FilterRule]:
    """Parse a selector=level filter expression."""
    return _parse_filter_rules(expr, "/filter")


def parse_routing(expr: str) -> List[RoutingRule]:
    """Parse a selector=>sink routing expression."""
    return _parse_routing_rules(expr, "/routing")


def parse_policy(doc: Mapping[str, Any]) -> Dict[str, Any]:
    """Validate a policy document and its filter/routing/selector grammar."""
    errors = validate("policy", doc)
    if errors:
        raise PreconoValidationError(errors)
    policy = dict(doc)
    policy.setdefault("schema_version", SCHEMA_VERSION)
    if "filter" in policy:
        _parse_filter_rules(policy["filter"], "/filter")
    if "routing" in policy:
        _parse_routing_rules(policy["routing"], "/routing")
    for index, entry in enumerate(policy.get("escalations") or []):
        _validate_selector(
            entry.get("selector"), "/escalations/{}/selector".format(index)
        )
    for index, entry in enumerate(policy.get("suppressions") or []):
        _validate_selector(
            entry.get("selector"), "/suppressions/{}/selector".format(index)
        )
    return policy


def _message_dict(message: Any) -> Mapping[str, Any]:
    if hasattr(message, "to_dict"):
        return message.to_dict()
    if isinstance(message, Mapping):
        return message
    raise TypeError("expected a message mapping or model")


def _candidate_names(message: Mapping[str, Any]) -> List[str]:
    target = detect_message_target(message)
    names: List[str] = []
    if target == "diagnostic":
        for key in ("code", "source"):
            value = message.get(key)
            if isinstance(value, str):
                names.append(value)
    elif target == "log_event":
        channel = message.get("channel")
        if isinstance(channel, str):
            names.append(channel)
            names.append(channel.split(".")[0])
    elif target == "channel":
        for key in ("name", "source"):
            value = message.get(key)
            if isinstance(value, str):
                names.append(value)
    return names


def _selector_matches(selector: str, names: Sequence[str]) -> bool:
    segments = selector.split(".")
    for name in names:
        name_segments = name.split(".")
        if len(segments) <= len(name_segments) and all(
            segment == "*" or segment == candidate
            for segment, candidate in zip(segments, name_segments)
        ):
            return True
    return False


def _most_specific(rules: Sequence[Any], names: Sequence[str], attr: str = "selector") -> Any:
    best = None
    best_length = -1
    for rule in rules:
        selector = getattr(rule, attr) if not isinstance(rule, Mapping) else rule[attr]
        if not _selector_matches(selector, names):
            continue
        length = len(selector.split("."))
        if length >= best_length:
            best = rule
            best_length = length
    return best


def _parse_instant(value: str) -> datetime:
    match = _DATE_TIME.match(value)
    if match is None:
        raise ValueError("invalid RFC 3339 timestamp: {!r}".format(value))
    year, month, day, hour, minute, second = (
        int(match.group(index)) for index in range(1, 7)
    )
    fraction = match.group(7) or ""
    microsecond = int((fraction + "000000")[:6])
    zone = match.group(8)
    if zone in ("Z", "z"):
        tz = timezone.utc
    else:
        sign = 1 if zone[0] == "+" else -1
        offset = timedelta(
            hours=int(zone[1:3]), minutes=int(zone[4:6])
        )
        tz = timezone(sign * offset)
    return datetime(
        year, month, day, hour, minute, second, microsecond, tzinfo=tz
    )


def _evaluate(policy: Mapping[str, Any], message: Any, now: str) -> Dict[str, Any]:
    message_data = _message_dict(message)
    target = detect_message_target(message_data)
    names = _candidate_names(message_data)
    is_diagnostic = target == "diagnostic"

    severity: Optional[str] = (
        message_data.get("severity") if is_diagnostic else None
    )

    if is_diagnostic:
        escalations = policy.get("escalations") or []
        escalation = _most_specific(escalations, names)
        if escalation is not None:
            candidate = escalation.get("severity")
            if candidate in _SEVERITY_ORDER and severity in _SEVERITY_ORDER:
                if _SEVERITY_ORDER[candidate] > _SEVERITY_ORDER[severity]:
                    severity = candidate

    sinks: List[str] = []
    if "routing" in policy:
        routing = _parse_routing_rules(policy["routing"], "/routing")
        route = _most_specific(routing, names)
        if route is not None:
            sinks = [route.sink]

    filter_failed = False
    if "filter" in policy:
        rules = _parse_filter_rules(policy["filter"], "/filter")
        rule = _most_specific(rules, names)
        if rule is not None:
            effective_level: Optional[str] = None
            if is_diagnostic and severity in _SEVERITY_TO_LEVEL:
                effective_level = _SEVERITY_TO_LEVEL[severity]
            elif target == "log_event":
                level = message_data.get("level")
                effective_level = level if isinstance(level, str) else None
            if (
                effective_level in _LEVEL_ORDER
                and _LEVEL_ORDER[rule.level] > _LEVEL_ORDER[effective_level]
            ):
                filter_failed = True

    suppressed = False
    now_instant = _parse_instant(now)
    for entry in policy.get("suppressions") or []:
        selector = entry.get("selector")
        if not isinstance(selector, str) or not _selector_matches(selector, names):
            continue
        expires = entry.get("expires")
        if isinstance(expires, str) and _parse_instant(expires) >= now_instant:
            suppressed = True
            break

    sampled_out = False
    sampling = policy.get("sampling")
    if isinstance(sampling, Mapping):
        rate = sampling.get("rate", 1)
        digest = hashlib.sha256(
            canonical_json(message_data).encode("utf-8")
        ).hexdigest()
        value = int(digest[:8], 16)
        if not (value / 4294967296.0 < rate):
            sampled_out = True

    reason: Optional[str] = None
    if filter_failed:
        reason = "filter"
    elif suppressed:
        reason = "suppression"
    elif sampled_out:
        reason = "sampling"

    return {
        "emit": reason is None,
        "sinks": sinks,
        "severity": severity if is_diagnostic else None,
        "reason": reason,
    }


def evaluate_policy(
    policy: Mapping[str, Any], message: Any, now: str
) -> Dict[str, Any]:
    """Evaluate a policy against one message at instant ``now``."""
    parsed = parse_policy(policy)
    return _evaluate(parsed, message, now)


def apply_policy(
    policy: Mapping[str, Any], messages: Sequence[Any], now: str
) -> List[Dict[str, Any]]:
    """Evaluate a policy over messages in order, applying the emit budget."""
    parsed = parse_policy(policy)
    budget = parsed.get("budget")
    remaining: Optional[int]
    if isinstance(budget, Mapping):
        remaining = int(budget.get("max", 0))
    else:
        remaining = None
    decisions: List[Dict[str, Any]] = []
    for message in messages:
        decision = _evaluate(parsed, message, now)
        if decision["emit"] and remaining is not None:
            if remaining <= 0:
                decision = dict(decision)
                decision["emit"] = False
                decision["reason"] = "budget"
            else:
                remaining -= 1
        decisions.append(decision)
    return decisions
