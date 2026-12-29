"""A diagnostic related to another diagnostic."""

from dataclasses import dataclass, field
from typing import Any, Dict, Mapping, Optional

from .exceptions import PreconoValidationError
from .location import Location
from .validation import validate
from .validation_error import ValidationError

_KNOWN_KEYS = ("code", "message", "location")


@dataclass(frozen=True)
class RelatedDiagnostic:
    code: str
    message: Optional[str] = None
    location: Optional[Location] = None
    unmapped: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "RelatedDiagnostic":
        payload = dict(data)
        probe = {
            "code": "PRECONO_RELATED_CHECK",
            "severity": "error",
            "message": "related diagnostic validation probe",
            "source": "precono",
            "related": [payload],
        }
        errors = validate("diagnostic", probe)
        if errors:
            rebased = []
            for error in errors:
                pointer = error.pointer
                if pointer.startswith("/related/0"):
                    pointer = pointer[len("/related/0"):]
                rebased.append(ValidationError(pointer, error.keyword, error.message))
            raise PreconoValidationError(rebased)
        location = (
            Location.from_dict(payload["location"]) if "location" in payload else None
        )
        unmapped = {key: value for key, value in payload.items() if key not in _KNOWN_KEYS}
        return cls(
            code=payload["code"],
            message=payload.get("message"),
            location=location,
            unmapped=unmapped,
        )

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"code": self.code}
        if self.message is not None:
            out["message"] = self.message
        if self.location is not None:
            out["location"] = self.location.to_dict()
        for key, value in self.unmapped.items():
            if key not in _KNOWN_KEYS:
                out[key] = value
        return out
