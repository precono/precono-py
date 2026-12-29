"""Half-open character offset range within a document's text."""

from dataclasses import dataclass
from typing import Any, Dict, Mapping

from .exceptions import PreconoValidationError
from .validation import validate
from .validation_error import ValidationError


@dataclass(frozen=True)
class Span:
    start: int
    end: int

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Span":
        payload = dict(data)
        errors = validate("location", {"span": payload})
        if errors:
            raise PreconoValidationError(
                [
                    ValidationError(
                        error.pointer[len("/span"):]
                        if error.pointer.startswith("/span")
                        else error.pointer,
                        error.keyword,
                        error.message,
                    )
                    for error in errors
                ]
            )
        return cls(start=payload["start"], end=payload["end"])

    def to_dict(self) -> Dict[str, Any]:
        return {"start": self.start, "end": self.end}
