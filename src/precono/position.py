"""A point in the artifact's text: offset, line, or column."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional

from .exceptions import PreconoValidationError
from .validation import validate
from .validation_error import ValidationError

_KNOWN_KEYS = ("offset", "line", "column")


def validate_position(payload: Mapping[str, Any]) -> List[ValidationError]:
    """Validate a raw position hash through the Location schema."""
    probe = {"range": {"start": dict(payload), "end": {"offset": 0}}}
    errors = []
    for error in validate("location", probe):
        if error.pointer.startswith("/range/start"):
            pointer = error.pointer[len("/range/start"):]
        else:
            pointer = error.pointer
        errors.append(ValidationError(pointer, error.keyword, error.message))
    return errors


@dataclass(frozen=True)
class Position:
    offset: Optional[int] = None
    line: Optional[int] = None
    column: Optional[int] = None
    unmapped: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Position":
        payload = dict(data)
        errors = validate_position(payload)
        if errors:
            raise PreconoValidationError(errors)
        unmapped = {
            key: value for key, value in payload.items() if key not in _KNOWN_KEYS
        }
        return cls(
            offset=payload.get("offset"),
            line=payload.get("line"),
            column=payload.get("column"),
            unmapped=unmapped,
        )

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        if self.offset is not None:
            out["offset"] = self.offset
        if self.line is not None:
            out["line"] = self.line
        if self.column is not None:
            out["column"] = self.column
        for key, value in self.unmapped.items():
            if key not in _KNOWN_KEYS:
                out[key] = value
        return out
