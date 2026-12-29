"""A registry aggregates profile fragments declared by libraries."""

import hashlib
from typing import Any, Dict, Iterable, List, Mapping, Optional

from .canonical_json import canonical_json
from .validation import validate_with_registry
from .validation_error import ValidationError
from .version import SCHEMA_VERSION


def profile_digest(profile: Mapping[str, Any]) -> str:
    """SHA-256 of the canonical JSON of a profile with the ``signature`` member removed."""
    unsigned = {
        key: value for key, value in profile.items() if key != "signature"
    }
    return hashlib.sha256(
        canonical_json(unsigned).encode("utf-8")
    ).hexdigest()


def describe_profile(profile: Mapping[str, Any]) -> Dict[str, Any]:
    """Return a discovery summary of a profile fragment."""
    codes = profile.get("codes")
    code_keys = sorted(codes.keys()) if isinstance(codes, Mapping) else []
    extensions = profile.get("extensions")
    extension_keys = (
        sorted(extensions.keys()) if isinstance(extensions, Mapping) else []
    )
    channels = profile.get("channels")
    channel_names: List[str] = []
    if isinstance(channels, list):
        for channel in channels:
            if isinstance(channel, Mapping) and isinstance(channel.get("name"), str):
                channel_names.append(channel["name"])
    return {
        "profile": profile.get("profile"),
        "profile_version": profile.get("profile_version", SCHEMA_VERSION),
        "source": profile.get("source"),
        "schema_version": profile.get("schema_version", SCHEMA_VERSION),
        "codes": code_keys,
        "channels": channel_names,
        "extensions": extension_keys,
        "code_prefixes": list(profile.get("code_prefixes") or []),
    }


class Registry:
    def __init__(self, profiles: Iterable[Mapping[str, Any]] = ()) -> None:
        self._profiles: List[Any] = [
            dict(profile) if isinstance(profile, Mapping) else profile
            for profile in profiles
        ]

    @property
    def profiles(self) -> List[Any]:
        return list(self._profiles)

    def validate(
        self, target: str, value: Any, strict: bool = False
    ) -> List[ValidationError]:
        return validate_with_registry(
            target, value, self._profiles, strict=strict
        )

    def sources(self) -> List[str]:
        sources: List[str] = []
        for profile in self._profiles:
            if isinstance(profile, Mapping):
                source = profile.get("source")
                if isinstance(source, str) and source not in sources:
                    sources.append(source)
        return sources

    def codes(self) -> Dict[str, Any]:
        codes: Dict[str, Any] = {}
        for profile in self._profiles:
            if isinstance(profile, Mapping) and isinstance(profile.get("codes"), Mapping):
                codes.update(profile["codes"])
        return codes

    def extensions(self) -> Dict[str, Any]:
        extensions: Dict[str, Any] = {}
        for profile in self._profiles:
            if isinstance(profile, Mapping) and isinstance(
                profile.get("extensions"), Mapping
            ):
                extensions.update(profile["extensions"])
        return extensions

    def channels(self) -> List[Any]:
        channels: List[Any] = []
        for profile in self._profiles:
            if isinstance(profile, Mapping) and isinstance(
                profile.get("channels"), list
            ):
                channels.extend(profile["channels"])
        return channels

    def resolve_code(self, code: str) -> Optional[str]:
        """Resolve a declared code or alias to its canonical entry key."""
        codes = self.codes()
        if code in codes:
            return code
        for key, entry in codes.items():
            if not isinstance(entry, Mapping):
                continue
            aliases = entry.get("aliases")
            if isinstance(aliases, list) and code in aliases:
                return key
        return None

    def describe_profile(self, profile: Mapping[str, Any]) -> Dict[str, Any]:
        return describe_profile(profile)
