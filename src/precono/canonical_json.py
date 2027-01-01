"""RFC 8785 JSON Canonicalization Scheme (JCS) for Precono messages."""

import json
import math
from typing import Any, Mapping

try:
    from . import _native
except ImportError:  # pragma: no cover - source tree without a built extension
    _native = None  # type: ignore[assignment]

_ESCAPES = {
    "\b": "\\b",
    "\f": "\\f",
    "\n": "\\n",
    "\r": "\\r",
    "\t": "\\t",
    '"': '\\"',
    "\\": "\\\\",
}


def _string(text: str) -> str:
    out = ['"']
    for char in text:
        escaped = _ESCAPES.get(char)
        if escaped is not None:
            out.append(escaped)
        elif ord(char) < 0x20:
            out.append("\\u{:04x}".format(ord(char)))
        else:
            out.append(char)
    out.append('"')
    return "".join(out)


def _number(value: float) -> str:
    """ECMAScript Number::toString formatting of a finite double (RFC 8785)."""
    if math.isnan(value) or math.isinf(value):
        raise ValueError("JCS does not allow NaN or Infinity")
    if value == 0:
        return "0"
    sign = "-" if value < 0 else ""
    text = repr(abs(value)).lower()
    mantissa, _, exp_part = text.partition("e")
    exponent = int(exp_part) if exp_part else 0
    if "." in mantissa:
        int_part, frac_part = mantissa.split(".")
    else:
        int_part, frac_part = mantissa, ""
    digits = (int_part + frac_part).lstrip("0")
    e10 = -len(frac_part) + exponent
    trimmed = digits.rstrip("0")
    e10 += len(digits) - len(trimmed)
    digits = trimmed or "0"

    k = len(digits)
    n = e10 + k
    if k <= n <= 21:
        return sign + digits + "0" * (n - k)
    if 0 < n <= 21:
        return sign + digits[:n] + "." + digits[n:]
    if -6 < n <= 0:
        return sign + "0." + "0" * (-n) + digits
    e = n - 1
    exp_sign = "-" if e < 0 else "+"
    if k == 1:
        return sign + digits + "e" + exp_sign + str(abs(e))
    return sign + digits[0] + "." + digits[1:] + "e" + exp_sign + str(abs(e))


def canonical_json(value: Any) -> str:
    """Return the RFC 8785 (JCS) canonical JSON text for ``value``."""
    if _native is not None:
        try:
            payload = json.dumps(
                value,
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            )
        except (TypeError, ValueError):
            payload = None
        if payload is not None:
            try:
                return _native.canonical_json(payload)
            except ValueError:
                pass
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, int):
        try:
            return _number(float(value))
        except OverflowError:
            raise ValueError("JCS does not allow NaN or Infinity")
    if isinstance(value, float):
        return _number(value)
    if isinstance(value, str):
        return _string(value)
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(canonical_json(item) for item in value) + "]"
    if isinstance(value, Mapping):
        for key in value:
            if not isinstance(key, str):
                raise TypeError("JSON object keys must be strings")
        ordered = sorted(
            value.items(), key=lambda item: item[0].encode("utf-16-be", "surrogatepass")
        )
        return (
            "{"
            + ",".join(
                _string(key) + ":" + canonical_json(item) for key, item in ordered
            )
            + "}"
        )
    raise TypeError("invalid JSON value: {!r}".format(type(value)))
