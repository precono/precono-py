"""Where a diagnostic applies within a document or input."""

from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional

from .exceptions import PreconoValidationError
from .span import Span
from .validation import validate


@dataclass(frozen=True)
class Location:
    document: Optional[str] = None
    element_id: Optional[str] = None
    line: Optional[int] = None
    column: Optional[int] = None
    span: Optional[Span] = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Location":
        payload = dict(data)
        errors = validate("location", payload)
        if errors:
            raise PreconoValidationError(errors)
        span = Span.from_dict(payload["span"]) if "span" in payload else None
        return cls(
            document=payload.get("document"),
            element_id=payload.get("element_id"),
            line=payload.get("line"),
            column=payload.get("column"),
            span=span,
        )

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        if self.document is not None:
            out["document"] = self.document
        if self.element_id is not None:
            out["element_id"] = self.element_id
        if self.line is not None:
            out["line"] = self.line
        if self.column is not None:
            out["column"] = self.column
        if self.span is not None:
            out["span"] = self.span.to_dict()
        return out
