"""Export adapters: SARIF, LSP diagnostics/code actions and OTLP logs."""

from typing import Any, Dict, List, Mapping, Optional, Tuple

from .derived import content_key
from .diagnostic import Diagnostic
from .diagnostics import Diagnostics

_SARIF_LEVEL = {
    "error": "error",
    "warning": "warning",
    "info": "note",
    "hint": "note",
}
_LSP_SEVERITY = {"error": 1, "warning": 2, "info": 3, "hint": 4}
_OTLP_SEVERITY = {
    "error": (17, "ERROR"),
    "warning": (13, "WARN"),
    "info": (9, "INFO"),
    "hint": (5, "DEBUG"),
}


def _diagnostic_dicts(diagnostics: Any) -> List[Dict[str, Any]]:
    if isinstance(diagnostics, Diagnostics):
        return [item.to_dict() for item in diagnostics.diagnostics]
    if isinstance(diagnostics, Diagnostic):
        return [diagnostics.to_dict()]
    if isinstance(diagnostics, Mapping):
        items = diagnostics.get("diagnostics", [])
        result: List[Dict[str, Any]] = []
        for item in items:
            if isinstance(item, Diagnostic):
                result.append(item.to_dict())
            elif isinstance(item, Mapping):
                result.append(dict(item))
            else:
                raise TypeError(
                    "unsupported diagnostic value: {!r}".format(type(item))
                )
        return result
    result = []
    for item in diagnostics:
        if isinstance(item, Diagnostic):
            result.append(item.to_dict())
        elif isinstance(item, Mapping):
            result.append(dict(item))
        else:
            raise TypeError("unsupported diagnostic value: {!r}".format(type(item)))
    return result


def _region(rng: Mapping[str, Any]) -> Dict[str, Any]:
    region: Dict[str, Any] = {}
    for end_name, prefix in (("start", "start"), ("end", "end")):
        position = rng.get(end_name)
        if not isinstance(position, Mapping):
            continue
        if "line" in position and position["line"] is not None:
            region[prefix + "Line"] = position["line"]
        if "column" in position and position["column"] is not None:
            region[prefix + "Column"] = position["column"]
    return region


def _physical_location(location: Mapping[str, Any]) -> Dict[str, Any]:
    physical: Dict[str, Any] = {}
    artifact = location.get("artifact")
    if artifact is not None:
        physical["artifactLocation"] = {"uri": artifact}
    rng = location.get("range")
    if isinstance(rng, Mapping):
        region = _region(rng)
        if region:
            physical["region"] = region
    return physical


def to_sarif(diagnostics: Any) -> Dict[str, Any]:
    """Project diagnostics into a SARIF 2.1.0 log."""
    items = _diagnostic_dicts(diagnostics)
    rules: List[Dict[str, Any]] = []
    seen_rules = set()
    for diagnostic in items:
        code = diagnostic["code"]
        if code in seen_rules:
            continue
        seen_rules.add(code)
        rules.append(
            {
                "id": code,
                "shortDescription": {"text": diagnostic["message"]},
            }
        )
    results: List[Dict[str, Any]] = []
    for diagnostic in items:
        result: Dict[str, Any] = {
            "ruleId": diagnostic["code"],
            "level": _SARIF_LEVEL[diagnostic["severity"]],
            "message": {"text": diagnostic["message"]},
            "partialFingerprints": {"precono/v1": content_key(diagnostic)},
        }
        location = diagnostic.get("location")
        if isinstance(location, Mapping):
            result["locations"] = [
                {"physicalLocation": _physical_location(location)}
            ]
        fix = diagnostic.get("fix")
        if isinstance(fix, Mapping):
            changes: List[Dict[str, Any]] = []
            diagnostic_location = diagnostic.get("location")
            for edit in fix.get("edits") or []:
                if not isinstance(edit, Mapping):
                    continue
                edit_location = edit.get("location")
                if not isinstance(edit_location, Mapping):
                    continue
                artifact = edit_location.get("artifact")
                if artifact is None and isinstance(diagnostic_location, Mapping):
                    artifact = diagnostic_location.get("artifact")
                if artifact is None:
                    continue
                replacement_text = (
                    edit["replacement"] if "replacement" in edit else ""
                )
                replacement: Dict[str, Any] = {
                    "insertedContent": {"text": replacement_text}
                }
                edit_range = edit_location.get("range")
                if isinstance(edit_range, Mapping):
                    region = _region(edit_range)
                    if region:
                        replacement["deletedRegion"] = region
                changes.append(
                    {
                        "artifactLocation": {"uri": artifact},
                        "replacements": [replacement],
                    }
                )
            if changes:
                result["fixes"] = [{"artifactChanges": changes}]
        results.append(result)
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "precono",
                        "informationUri": "https://www.precono.org",
                        "rules": rules,
                    }
                },
                "results": results,
            }
        ],
    }


def _utf16_length(text: str) -> int:
    return sum(2 if ord(char) > 0xFFFF else 1 for char in text)


def _position_to_lsp(
    position: Mapping[str, Any],
    location: Mapping[str, Any],
    documents: Mapping[str, str],
) -> Tuple[int, int]:
    artifact = location.get("artifact")
    text = documents.get(artifact) if isinstance(artifact, str) else None
    if isinstance(text, str) and "offset" in position:
        normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        offset = position["offset"]
        if offset < 0:
            offset = 0
        if offset > len(normalized):
            offset = len(normalized)
        prefix = normalized[:offset]
        line = prefix.count("\n")
        last_newline = prefix.rfind("\n")
        segment = prefix[last_newline + 1:]
        return line, _utf16_length(segment)
    if "line" in position and position["line"] is not None:
        line = position["line"] - 1
        column = position.get("column")
        character = (column - 1) if column is not None else 0
        return line, character
    return 0, 0


def _lsp_range(
    rng: Mapping[str, Any],
    location: Mapping[str, Any],
    documents: Mapping[str, str],
) -> Dict[str, Any]:
    start = rng.get("start")
    end = rng.get("end")
    start_map = start if isinstance(start, Mapping) else {}
    end_map = end if isinstance(end, Mapping) else {}
    start_line, start_char = _position_to_lsp(start_map, location, documents)
    end_line, end_char = _position_to_lsp(end_map, location, documents)
    return {
        "start": {"line": start_line, "character": start_char},
        "end": {"line": end_line, "character": end_char},
    }


def to_lsp(
    diagnostics: Any, documents: Optional[Mapping[str, str]] = None
) -> List[Dict[str, Any]]:
    """Project diagnostics into LSP Diagnostic objects."""
    docs = documents or {}
    projected: List[Dict[str, Any]] = []
    for diagnostic in _diagnostic_dicts(diagnostics):
        location = diagnostic.get("location")
        if not isinstance(location, Mapping):
            continue
        rng = location.get("range")
        if not isinstance(rng, Mapping):
            continue
        projected.append(
            {
                "range": _lsp_range(rng, location, docs),
                "severity": _LSP_SEVERITY[diagnostic["severity"]],
                "code": diagnostic["code"],
                "source": diagnostic["source"],
                "message": diagnostic["message"],
            }
        )
    return projected


def to_lsp_code_actions(
    diagnostics: Any, documents: Optional[Mapping[str, str]] = None
) -> List[Dict[str, Any]]:
    """Project diagnostic fixes into LSP quickfix code actions."""
    docs = documents or {}
    actions: List[Dict[str, Any]] = []
    for diagnostic in _diagnostic_dicts(diagnostics):
        fix = diagnostic.get("fix")
        if not isinstance(fix, Mapping):
            continue
        changes: Dict[str, List[Dict[str, Any]]] = {}
        for edit in fix.get("edits") or []:
            if not isinstance(edit, Mapping):
                continue
            edit_location = edit.get("location")
            if not isinstance(edit_location, Mapping):
                continue
            artifact = edit_location.get("artifact")
            if not isinstance(artifact, str):
                continue
            rng = edit_location.get("range")
            if not isinstance(rng, Mapping):
                continue
            new_text = edit["replacement"] if "replacement" in edit else ""
            changes.setdefault(artifact, []).append(
                {
                    "range": _lsp_range(rng, edit_location, docs),
                    "newText": new_text,
                }
            )
        if changes:
            actions.append(
                {
                    "title": "Apply fix for {}".format(diagnostic["code"]),
                    "kind": "quickfix",
                    "edit": {"changes": changes},
                }
            )
    return actions


def _string_attribute(key: str, value: Any) -> Dict[str, Any]:
    return {"key": key, "value": {"stringValue": value}}


def _int_attribute(key: str, value: Any) -> Dict[str, Any]:
    return {"key": key, "value": {"intValue": str(value)}}


def to_otlp(diagnostics: Any) -> Dict[str, Any]:
    """Project diagnostics into OTLP JSON log records."""
    records: List[Dict[str, Any]] = []
    for diagnostic in _diagnostic_dicts(diagnostics):
        severity = diagnostic["severity"]
        severity_number, severity_text = _OTLP_SEVERITY[severity]
        attributes: List[Dict[str, Any]] = []
        for source_key, wire_key in (
            ("code", "precono.code"),
            ("severity", "precono.severity"),
            ("source", "precono.source"),
            ("correlation_id", "precono.correlation_id"),
        ):
            value = diagnostic.get(source_key)
            if value is not None:
                attributes.append(_string_attribute(wire_key, value))
        location = diagnostic.get("location")
        if isinstance(location, Mapping):
            for source_key, wire_key in (
                ("artifact", "precono.location.artifact"),
                ("pointer", "precono.location.pointer"),
                ("pointer_scheme", "precono.location.pointer_scheme"),
                ("symbol", "precono.location.symbol"),
            ):
                value = location.get(source_key)
                if value is not None:
                    attributes.append(_string_attribute(wire_key, value))
            rng = location.get("range")
            if isinstance(rng, Mapping):
                for end_name in ("start", "end"):
                    position = rng.get(end_name)
                    if not isinstance(position, Mapping):
                        continue
                    for coordinate in ("offset", "line", "column"):
                        value = position.get(coordinate)
                        if value is not None:
                            attributes.append(
                                _int_attribute(
                                    "precono.location.range.{}.{}".format(
                                        end_name, coordinate
                                    ),
                                    value,
                                )
                            )
        records.append(
            {
                "severityNumber": severity_number,
                "severityText": severity_text,
                "body": {"stringValue": diagnostic["message"]},
                "attributes": attributes,
            }
        )
    return {
        "resourceLogs": [
            {
                "resource": {
                    "attributes": [
                        {
                            "key": "service.name",
                            "value": {"stringValue": "precono"},
                        }
                    ]
                },
                "scopeLogs": [
                    {
                        "scope": {"name": "precono"},
                        "logRecords": records,
                    }
                ],
            }
        ]
    }
