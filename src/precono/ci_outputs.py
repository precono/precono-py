"""CI-native projections: GitHub annotations, JUnit, Checkstyle, Code Climate."""

from typing import Any, Dict, List, Mapping

from ._diagnostic_values import diagnostic_dicts
from .canonical_json import canonical_json
from .derived import content_key

_XML_ESCAPES = {
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&apos;",
}

_GITHUB_COMMAND = {
    "error": "error",
    "warning": "warning",
    "info": "notice",
    "hint": "notice",
}


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _xml_escape(value: Any) -> str:
    text = value if isinstance(value, str) else str(value)
    return "".join(_XML_ESCAPES.get(char, char) for char in text)


def _start_position(diagnostic: Mapping[str, Any]) -> Mapping[str, Any]:
    location = diagnostic.get("location")
    if not isinstance(location, Mapping):
        return {}
    rng = location.get("range")
    if not isinstance(rng, Mapping):
        return {}
    start = rng.get("start")
    return start if isinstance(start, Mapping) else {}


def _artifact(diagnostic: Mapping[str, Any]) -> str:
    location = diagnostic.get("location")
    if isinstance(location, Mapping):
        artifact = location.get("artifact")
        if isinstance(artifact, str):
            return artifact
    return ""


def _github_escape_data(text: str) -> str:
    return (
        text.replace("%", "%25")
        .replace("\r", "%0D")
        .replace("\n", "%0A")
    )


def _github_escape_property(text: str) -> str:
    return _github_escape_data(text).replace(":", "%3A").replace(",", "%2C")


def to_github_annotations(diagnostics: Any) -> str:
    """Render GitHub Actions workflow annotation lines."""
    lines: List[str] = []
    for diagnostic in diagnostic_dicts(diagnostics):
        severity = diagnostic.get("severity")
        command = (
            _GITHUB_COMMAND.get(severity, "notice")
            if isinstance(severity, str)
            else "notice"
        )
        props: List[str] = []
        location = diagnostic.get("location")
        if isinstance(location, Mapping):
            artifact = location.get("artifact")
            if isinstance(artifact, str):
                props.append("file=" + _github_escape_property(artifact))
        start = _start_position(diagnostic)
        line = start.get("line")
        column = start.get("column")
        if _is_int(line):
            props.append("line={}".format(line))
        if _is_int(column):
            props.append("col={}".format(column))
        code = diagnostic.get("code")
        if code is not None:
            props.append("title=" + _github_escape_property(str(code)))
        message = diagnostic.get("message", "")
        if not isinstance(message, str):
            message = str(message)
        prefix = "::" + command
        if props:
            prefix += " " + ",".join(props)
        lines.append(prefix + "::" + _github_escape_data(message) + "\n")
    return "".join(lines)


def _junit_location(diagnostic: Mapping[str, Any]) -> str:
    artifact = _artifact(diagnostic)
    if not artifact:
        return ""
    position = artifact
    start = _start_position(diagnostic)
    line = start.get("line")
    column = start.get("column")
    if _is_int(line):
        position += ":" + str(line)
        if _is_int(column):
            position += ":" + str(column)
    return position


def to_junit(diagnostics: Any) -> str:
    """Render a JUnit XML testsuite document."""
    items = diagnostic_dicts(diagnostics)
    failures = sum(1 for item in items if item.get("severity") == "error")
    skipped = len(items) - failures
    lines = [
        '<testsuite name="precono" tests="{}" failures="{}" skipped="{}">'.format(
            len(items), failures, skipped
        )
    ]
    for diagnostic in items:
        artifact = _artifact(diagnostic)
        classname = artifact if artifact else "precono"
        lines.append(
            '  <testcase classname="{}" name="{}">'.format(
                _xml_escape(classname),
                _xml_escape(diagnostic.get("code", "")),
            )
        )
        severity = diagnostic.get("severity")
        message = diagnostic.get("message", "")
        if severity == "error":
            lines.append(
                '    <failure message="{}" type="{}">{}</failure>'.format(
                    _xml_escape(message),
                    _xml_escape(severity),
                    _xml_escape(_junit_location(diagnostic)),
                )
            )
        else:
            lines.append(
                '    <skipped message="{}"/>'.format(_xml_escape(message))
            )
        lines.append("  </testcase>")
    lines.append("</testsuite>")
    return "\n".join(lines) + "\n"


def to_checkstyle(diagnostics: Any) -> str:
    """Render a Checkstyle XML report."""
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<checkstyle version="4.3">',
    ]
    for diagnostic in diagnostic_dicts(diagnostics):
        lines.append(
            '  <file name="{}">'.format(_xml_escape(_artifact(diagnostic)))
        )
        attributes: List[str] = []
        start = _start_position(diagnostic)
        line = start.get("line")
        column = start.get("column")
        if _is_int(line):
            attributes.append('line="{}"'.format(line))
        if _is_int(column):
            attributes.append('column="{}"'.format(column))
        attributes.append(
            'severity="{}"'.format(_xml_escape(diagnostic.get("severity", "")))
        )
        attributes.append(
            'message="{}"'.format(_xml_escape(diagnostic.get("message", "")))
        )
        attributes.append(
            'source="{}"'.format(
                _xml_escape("precono." + str(diagnostic.get("code", "")))
            )
        )
        lines.append("    <error {} />".format(" ".join(attributes)))
        lines.append("  </file>")
    lines.append("</checkstyle>")
    return "\n".join(lines) + "\n"


def to_codeclimate(diagnostics: Any) -> str:
    """Render a Code Climate JSON issue stream (canonical JSON + LF)."""
    issues: List[Dict[str, Any]] = []
    for diagnostic in diagnostic_dicts(diagnostics):
        severity = diagnostic.get("severity")
        if severity == "error":
            categories = ["Bug"]
            climate_severity = "major"
        elif severity == "warning":
            categories = ["Style"]
            climate_severity = "minor"
        else:
            categories = ["Style"]
            climate_severity = "info"
        line = _start_position(diagnostic).get("line")
        if not _is_int(line):
            line = 1
        issues.append(
            {
                "type": "issue",
                "check_name": diagnostic.get("code"),
                "description": diagnostic.get("message", ""),
                "categories": categories,
                "severity": climate_severity,
                "location": {
                    "path": _artifact(diagnostic),
                    "lines": {"begin": line, "end": line},
                },
                "fingerprint": content_key(diagnostic),
            }
        )
    return canonical_json(issues) + "\n"
