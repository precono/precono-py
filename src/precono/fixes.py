"""Machine-applicable fix applier over artifact source texts."""

from typing import Any, Dict, List, Mapping, Tuple, cast

from ._diagnostic_values import diagnostic_dicts

Edit = Tuple[int, int, str]


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def apply_fixes(
    sources: Mapping[str, str],
    diagnostics: Any,
    unsafe: bool = False,
) -> Dict[str, Any]:
    """Apply safe (or optionally unsafe) edits to the given artifact texts."""
    result_sources: Dict[str, str] = {
        artifact: text for artifact, text in sources.items()
    }
    accepted: Dict[str, List[Edit]] = {artifact: [] for artifact in sources}
    applied = 0
    skipped = 0

    for diagnostic in diagnostic_dicts(diagnostics):
        fix = diagnostic.get("fix")
        if not isinstance(fix, Mapping):
            continue
        edits = fix.get("edits")
        if not isinstance(edits, list) or not edits:
            continue
        applicability = fix.get("applicability")
        allowed = applicability == "safe" or (
            bool(unsafe) and applicability == "unsafe"
        )
        for edit in edits:
            if not allowed or not isinstance(edit, Mapping):
                skipped += 1
                continue
            location = edit.get("location")
            if not isinstance(location, Mapping):
                skipped += 1
                continue
            artifact = location.get("artifact")
            if not isinstance(artifact, str) or artifact not in sources:
                skipped += 1
                continue
            rng = location.get("range")
            if not isinstance(rng, Mapping):
                skipped += 1
                continue
            start_position = rng.get("start")
            end_position = rng.get("end")
            if not isinstance(start_position, Mapping) or not isinstance(
                end_position, Mapping
            ):
                skipped += 1
                continue
            start = start_position.get("offset")
            end = end_position.get("offset")
            if not (_is_int(start) and _is_int(end)):
                skipped += 1
                continue
            start = cast(int, start)
            end = cast(int, end)
            text = sources[artifact]
            if not (0 <= start <= end <= len(text)):
                skipped += 1
                continue
            if any(
                (start < other_end and other_start < end)
                or start == other_start
                for other_start, other_end, _ in accepted[artifact]
            ):
                skipped += 1
                continue
            replacement = edit.get("replacement")
            if not isinstance(replacement, str):
                replacement = ""
            accepted[artifact].append((start, end, replacement))
            applied += 1

    for artifact, edits in accepted.items():
        if not edits:
            continue
        text = result_sources[artifact]
        ordered = sorted(edits, key=lambda item: (item[0], item[1]))
        pieces: List[str] = []
        cursor = 0
        for start, end, replacement in ordered:
            pieces.append(text[cursor:start])
            pieces.append(replacement)
            cursor = end
        pieces.append(text[cursor:])
        result_sources[artifact] = "".join(pieces)

    return {
        "sources": result_sources,
        "applied": applied,
        "skipped": skipped,
    }
