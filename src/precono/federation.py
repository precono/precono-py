"""Federation helpers: schema-version negotiation and signed-profile trust."""

import re
from typing import Any, Iterable, Mapping, Optional, Sequence, cast

from .registry import profile_digest

_VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")


def _minor_keys(versions: Optional[Iterable[Any]]) -> set:
    keys = set()
    for version in versions or ():
        if not isinstance(version, str):
            continue
        match = _VERSION_RE.fullmatch(version)
        if match is None:
            continue
        parts = version.split(".")
        keys.add((int(parts[0]), int(parts[1])))
    return keys


def negotiate_schema(
    offered: Optional[Sequence[Any]], supported: Optional[Sequence[Any]]
) -> Optional[str]:
    """Return the highest common ``<major>.<minor>`` schema line, or ``None``."""
    common = _minor_keys(offered) & _minor_keys(supported)
    if not common:
        return None
    major, minor = max(common)
    return "{}.{}".format(major, minor)


def profile_trust(
    profile: Mapping[str, Any],
    trusted_keys: Optional[Mapping[str, Any]],
    revoked_keyids: Optional[Iterable[Any]],
) -> str:
    """Classify a signed profile against pinned digests and revocations.

    Precedence: ``unsigned``, ``revoked``, ``unknown_key``, ``digest_mismatch``,
    ``trusted``.
    """
    signature = profile.get("signature") if isinstance(profile, Mapping) else None
    if not isinstance(signature, Mapping):
        return "unsigned"
    keyid = signature.get("keyid")
    if keyid in (revoked_keyids or ()):
        return "revoked"
    trusted = trusted_keys if isinstance(trusted_keys, Mapping) else {}
    if keyid not in trusted:
        return "unknown_key"
    expected = trusted[cast(str, keyid)]
    if not isinstance(expected, str):
        return "digest_mismatch"
    if profile_digest(profile).lower() != expected.lower():
        return "digest_mismatch"
    return "trusted"
