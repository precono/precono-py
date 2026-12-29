"""A registry aggregates profile fragments declared by libraries."""

from typing import Any, Dict, Iterable, List, Mapping

from .validation import validate_with_registry
from .validation_error import ValidationError


class Registry:
    def __init__(self, profiles: Iterable[Mapping[str, Any]] = ()) -> None:
        self._profiles: List[Any] = [
            dict(profile) if isinstance(profile, Mapping) else profile
            for profile in profiles
        ]

    @property
    def profiles(self) -> List[Any]:
        return list(self._profiles)

    def validate(self, target: str, value: Any) -> List[ValidationError]:
        return validate_with_registry(target, value, self._profiles)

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
