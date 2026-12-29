"""A half-open range between two positions in the artifact's text."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping

from .exceptions import PreconoValidationError
from .position import Position
from .validation import validate
from .validation_error import ValidationError

_KNOWN_KEYS = ("start", "end")


def validate_range(payload: Mapping[str, Any]) -> List[ValidationError]:
    """Validate a raw range hash through the Location schema."""
    errors = []
    for error in validate("location", {"range": dict(payload)}):
        if error.pointer.startswith("/range"):
            pointer = error.pointer[len("/range"):]
        else:
            pointer = error.pointer
        errors.append(ValidationError(pointer, error.keyword, error.message))
    return errors


@dataclass(frozen=True)
class Range:
    start: Position
    end: Position
    unmapped: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Range":
        payload = dict(data)
        errors = validate_range(payload)
        if errors:
            raise PreconoValidationError(errors)
        unmapped = {
            key: value for key, value in payload.items() if key not in _KNOWN_KEYS
        }
        return cls(
            start=Position.from_dict(payload["start"]),
            end=Position.from_dict(payload["end"]),
            unmapped=unmapped,
        )

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"start": self.start.to_dict(), "end": self.end.to_dict()}
        for key, value in self.unmapped.items():
            if key not in _KNOWN_KEYS:
                out[key] = value
        return out
