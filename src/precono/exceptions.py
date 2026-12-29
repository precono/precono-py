"""Exception raised when a Precono model fails validation."""

from typing import Iterable, List

from .validation_error import ValidationError


class PreconoValidationError(ValueError):
    """Raised when a Precono model fails schema validation."""

    def __init__(self, errors: Iterable[ValidationError]) -> None:
        self.errors: List[ValidationError] = list(errors)
        summary = ", ".join(
            "{} [{}]".format(error.pointer if error.pointer else "/", error.keyword)
            for error in self.errors
        )
        super().__init__("Precono validation failed: " + summary)
