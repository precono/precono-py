"""SARIF 2.1.0 ingestion: convert SARIF logs into Precono diagnostics."""

from typing import Any, Dict, List, Mapping, Optional

from .version import SCHEMA_VERSION

_LEVEL_SEVERITY = {
    "error": "error",
    "warning": "warning",
    "note": "info",
    "none": "hint",
}


def _ascii_case(character: str, lower: bool) -> str:
    code = ord(character)
    if 65 <= code <= 90:
        return chr(code + 32) if lower else character
    if 97 <= code <= 122:
        return character if lower else chr(code - 32)
    return character


def _normalize_identifier(raw: str, lower: bool) -> str:
    mapped = "".join(_ascii_case(character, lower) for character in raw)
    out: List[str] = []
    for character in mapped:
        if character.isascii() and character.isalnum():
            out.append(character)
        elif out and out[-1] != "_":
            out.append("_")
    trimmed = "".join(out).strip("_")
    if lower:
        if not trimmed:
            return "sarif"
        if not ("a" <= trimmed[0] <= "z"):
            return "sarif_" + trimmed
        return trimmed
    if not trimmed:
        return "SARIF_UNKNOWN"
    if not ("A" <= trimmed[0] <= "Z"):
        return "SARIF_" + trimmed
    return trimmed


def _positive_int(value: Any) -> Optional[int]:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 1:
        return value
    return None


def _map_region(region: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(region, Mapping):
        return None
    start_line = _positive_int(region.get("startLine"))
    if start_line is None:
        return None
    start_column = _positive_int(region.get("startColumn"))
    end_line = _positive_int(region.get("endLine"))
    end_column = _positive_int(region.get("endColumn"))
    start: Dict[str, Any] = {"line": start_line}
    if start_column is not None:
        start["column"] = start_column
    end: Dict[str, Any] = {"line": end_line if end_line is not None else start_line}
    if end_column is not None:
        end["column"] = end_column
    elif (end_line is None or end_line == start_line) and start_column is not None:
        end["column"] = start_column
    return {"start": start, "end": end}


def _map_location(physical: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(physical, Mapping):
        return None
    location: Dict[str, Any] = {}
    artifact_location = physical.get("artifactLocation")
    if isinstance(artifact_location, Mapping):
        uri = artifact_location.get("uri")
        if isinstance(uri, str) and uri:
            location["artifact"] = uri
    region = _map_region(physical.get("region"))
    if region is not None:
        location["range"] = region
    return location or None


def _message_text(message: Any) -> Optional[str]:
    if not isinstance(message, Mapping):
        return None
    for key in ("text", "markdown"):
        value = message.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def _level_to_severity(level: str) -> str:
    return _LEVEL_SEVERITY.get(level, "warning")


def _map_fix(result: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    fixes = result.get("fixes")
    if not isinstance(fixes, list) or not fixes:
        return None
    fix = fixes[0]
    if not isinstance(fix, Mapping):
        return None
    edits: List[Dict[str, Any]] = []
    changes = fix.get("artifactChanges")
    if isinstance(changes, list):
        for change in changes:
            if not isinstance(change, Mapping):
                continue
            artifact_location = change.get("artifactLocation")
            if not isinstance(artifact_location, Mapping):
                continue
            uri = artifact_location.get("uri")
            if not isinstance(uri, str) or not uri:
                continue
            replacements = change.get("replacements")
            if not isinstance(replacements, list):
                continue
            for replacement in replacements:
                if not isinstance(replacement, Mapping):
                    continue
                region = _map_region(replacement.get("deletedRegion"))
                if region is None:
                    continue
                edit: Dict[str, Any] = {
                    "location": {"artifact": uri, "range": region}
                }
                inserted = replacement.get("insertedContent")
                if isinstance(inserted, Mapping):
                    text = inserted.get("text")
                    if isinstance(text, str) and text:
                        edit["replacement"] = text
                edits.append(edit)
    if not edits:
        return None
    mapped: Dict[str, Any] = {"applicability": "unsafe"}
    rationale = _message_text(fix.get("description"))
    if rationale is not None:
        mapped["rationale"] = rationale
    mapped["edits"] = edits
    return mapped


def _map_related(result: Mapping[str, Any], code: str) -> List[Dict[str, Any]]:
    mapped: List[Dict[str, Any]] = []
    related = result.get("relatedLocations")
    if not isinstance(related, list):
        return mapped
    for item in related:
        if not isinstance(item, Mapping):
            continue
        message = _message_text(item.get("message"))
        location = _map_location(item.get("physicalLocation"))
        if message is None and location is None:
            continue
        entry: Dict[str, Any] = {"code": code}
        if message is not None:
            entry["message"] = message
        if location is not None:
            entry["location"] = location
        mapped.append(entry)
    return mapped


def _rule_level(rule: Any) -> Optional[str]:
    if not isinstance(rule, Mapping):
        return None
    configuration = rule.get("defaultConfiguration")
    if not isinstance(configuration, Mapping):
        return None
    level = configuration.get("level")
    return level if isinstance(level, str) else None


def _map_run(run: Any) -> List[Dict[str, Any]]:
    diagnostics: List[Dict[str, Any]] = []
    if not isinstance(run, Mapping):
        return diagnostics
    driver: Optional[Mapping[str, Any]] = None
    tool = run.get("tool")
    if isinstance(tool, Mapping):
        candidate = tool.get("driver")
        if isinstance(candidate, Mapping):
            driver = candidate
    name = ""
    if driver is not None:
        driver_name = driver.get("name")
        if isinstance(driver_name, str):
            name = driver_name
    source = _normalize_identifier(name if name else "sarif", True)
    rules: List[Any] = []
    if driver is not None:
        driver_rules = driver.get("rules")
        if isinstance(driver_rules, list):
            rules = driver_rules
    results = run.get("results")
    if not isinstance(results, list):
        return diagnostics
    for result in results:
        if not isinstance(result, Mapping):
            continue
        kind = result.get("kind")
        if not isinstance(kind, str):
            kind = "fail"
        if kind in ("pass", "notApplicable"):
            continue
        raw: Optional[str] = None
        rule: Any = None
        rule_id = result.get("ruleId")
        if isinstance(rule_id, str) and rule_id:
            raw = rule_id
            for candidate_rule in rules:
                if (
                    isinstance(candidate_rule, Mapping)
                    and isinstance(candidate_rule.get("id"), str)
                    and candidate_rule.get("id") == rule_id
                ):
                    rule = candidate_rule
                    break
        if rule is None:
            rule_index = result.get("ruleIndex")
            if (
                isinstance(rule_index, int)
                and not isinstance(rule_index, bool)
                and 0 <= rule_index < len(rules)
            ):
                rule = rules[rule_index]
                if raw is None and isinstance(rule, Mapping):
                    indexed_id = rule.get("id")
                    if isinstance(indexed_id, str) and indexed_id:
                        raw = indexed_id
        raw = raw if raw is not None else "SARIF_UNKNOWN"
        code = _normalize_identifier(raw, False)
        level = result.get("level")
        if not isinstance(level, str):
            level = _rule_level(rule)
        if level is None:
            level = "warning"
        severity = _level_to_severity(level)
        message = _message_text(result.get("message"))
        if message is None and isinstance(rule, Mapping):
            message = _message_text(rule.get("shortDescription"))
        if message is None:
            message = code
        diagnostic: Dict[str, Any] = {
            "code": code,
            "severity": severity,
            "message": message,
            "source": source,
        }
        suppressions = result.get("suppressions")
        if isinstance(suppressions, list) and suppressions:
            diagnostic["status"] = "suppressed"
        locations = result.get("locations")
        if isinstance(locations, list) and locations:
            first = locations[0]
            if isinstance(first, Mapping):
                location = _map_location(first.get("physicalLocation"))
                if location is not None:
                    diagnostic["location"] = location
        related = _map_related(result, code)
        if related:
            diagnostic["related"] = related
        fix = _map_fix(result)
        if fix is not None:
            diagnostic["fix"] = fix
        if raw != code:
            diagnostic["metadata"] = {"sarif_rule_id": raw}
        diagnostics.append(diagnostic)
    return diagnostics


def from_sarif(sarif: Any) -> Dict[str, Any]:
    """Ingest SARIF 2.1.0 logs into a Precono Diagnostics payload.

    Accepts a single SARIF log object or an array of log objects. Logs without
    a ``runs`` array contribute no diagnostics. Results with ``kind`` ``pass``
    or ``notApplicable`` are skipped.
    """
    logs = sarif if isinstance(sarif, list) else [sarif]
    diagnostics: List[Dict[str, Any]] = []
    for log in logs:
        if not isinstance(log, Mapping):
            continue
        runs = log.get("runs")
        if not isinstance(runs, list):
            continue
        for run in runs:
            diagnostics.extend(_map_run(run))
    return {
        "schema_version": SCHEMA_VERSION,
        "diagnostics": diagnostics,
    }
