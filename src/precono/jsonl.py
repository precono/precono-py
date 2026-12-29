"""Newline-delimited JSON helpers shared by stream models."""

from typing import Any, Callable, Iterable, List, Optional

from .canonical_json import canonical_json


def encode(items: Iterable[Any]) -> str:
    """Serialize models as one canonical (RFC 8785) JSON object per LF-terminated line."""
    return "".join(canonical_json(item.to_dict()) + "\n" for item in items)


def decode(payload: Optional[str], parse: Callable[[str], Any]) -> List[Any]:
    """Parse a JSONL string, ignoring blank lines, via ``parse`` per non-blank line."""
    return [
        parse(line)
        for line in str(payload or "").splitlines()
        if line.strip()
    ]
