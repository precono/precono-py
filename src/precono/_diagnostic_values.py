"""Internal normalisation of diagnostic inputs to plain JSON mappings."""

from typing import Any, Dict, List, Mapping

from .diagnostic import Diagnostic
from .diagnostics import Diagnostics


def diagnostic_dicts(diagnostics: Any) -> List[Dict[str, Any]]:
    """Return a list of plain diagnostic mappings from any supported input.

    Accepts a ``Diagnostics`` model, a single ``Diagnostic`` (or mapping), a
    Diagnostics payload mapping, or an iterable of ``Diagnostic`` / mappings.
    """
    if isinstance(diagnostics, Diagnostics):
        return [item.to_dict() for item in diagnostics.diagnostics]
    if isinstance(diagnostics, Diagnostic):
        return [diagnostics.to_dict()]
    if isinstance(diagnostics, Mapping):
        items = diagnostics.get("diagnostics")
        if isinstance(items, (list, tuple)):
            return diagnostic_dicts(items)
        if "code" in diagnostics:
            return [dict(diagnostics)]
        return []
    result: List[Dict[str, Any]] = []
    for item in diagnostics:
        if isinstance(item, Diagnostic):
            result.append(item.to_dict())
        elif isinstance(item, Mapping):
            result.append(dict(item))
        else:
            raise TypeError(
                "unsupported diagnostic value: {!r}".format(type(item))
            )
    return result
