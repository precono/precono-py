"""One validation problem: a JSON Pointer and the keyword that failed."""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class ValidationError:
    pointer: str
    keyword: str
    message: Optional[str] = None

    def to_dict(self):
        out = {"pointer": self.pointer, "keyword": self.keyword}
        if self.message is not None:
            out["message"] = self.message
        return out
