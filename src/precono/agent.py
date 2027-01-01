"""Deterministic agent-context projection of diagnostics."""

from typing import Any, List, Mapping, Optional, Sequence

from ._diagnostic_values import diagnostic_dicts


def _message_text(message: Any) -> str:
    text = message if isinstance(message, str) else str(message)
    return text.replace("\r", " ").replace("\n", " ")


def _location_line(diagnostic: Mapping[str, Any]) -> Optional[str]:
    location = diagnostic.get("location")
    if not isinstance(location, Mapping):
        return None
    artifact = location.get("artifact")
    if not isinstance(artifact, str) or not artifact:
        artifact = "<unknown>"
    position = ""
    rng = location.get("range")
    start = rng.get("start") if isinstance(rng, Mapping) else None
    if isinstance(start, Mapping):
        line = start.get("line")
        column = start.get("column")
        offset = start.get("offset")
        if line is not None:
            position = ":" + str(line)
            if column is not None:
                position += ":" + str(column)
        elif offset is not None:
            position = "+" + str(offset)
    return "  at {}{}\n".format(artifact, position)


def _fix_line(diagnostic: Mapping[str, Any]) -> Optional[str]:
    fix = diagnostic.get("fix")
    if not isinstance(fix, Mapping):
        return None
    applicability = fix.get("applicability")
    if not isinstance(applicability, str):
        return None
    line = "  fix({})".format(applicability)
    rationale = fix.get("rationale")
    if isinstance(rationale, str) and rationale:
        line += ": " + rationale
    return line + "\n"


def _render(items: Sequence[Mapping[str, Any]], shown: int) -> str:
    parts = ["precono diagnostics: {} of {}\n".format(shown, len(items))]
    for diagnostic in items[:shown]:
        parts.append(
            "- [{}] {}: {}\n".format(
                diagnostic.get("severity"),
                diagnostic.get("code"),
                _message_text(diagnostic.get("message", "")),
            )
        )
        location_line = _location_line(diagnostic)
        if location_line is not None:
            parts.append(location_line)
        fix_line = _fix_line(diagnostic)
        if fix_line is not None:
            parts.append(fix_line)
    return "".join(parts)


def to_agent_context(diagnostics: Any, budget: Optional[int] = None) -> str:
    """Render diagnostics as deterministic text, optionally within a token budget."""
    items = diagnostic_dicts(diagnostics)
    total = len(items)
    if budget is None:
        return _render(items, total)
    for shown in range(total, -1, -1):
        text = _render(items, shown)
        tokens = (len(text) + 3) // 4
        if tokens <= budget:
            return text
    return _render(items, 0)
