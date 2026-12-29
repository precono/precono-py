"""Content-addressed diagnostics, baselines, multiplicity and attestations."""

import hashlib
import json
from collections import Counter
from dataclasses import dataclass, field, replace
from typing import Any, Dict, Iterable, List, Mapping, Optional

from .canonical_json import canonical_json
from .diagnostic import Diagnostic
from .diagnostics import Diagnostics
from .exceptions import PreconoValidationError
from .validation_error import ValidationError
from .version import SCHEMA_VERSION

_SEVERITY_ORDER = ("hint", "info", "warning", "error")


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _as_diagnostic_list(diagnostics: Any) -> List[Diagnostic]:
    """Normalise a Diagnostics payload, model, or iterable into Diagnostic models."""
    if isinstance(diagnostics, Diagnostics):
        return list(diagnostics.diagnostics)
    if isinstance(diagnostics, Diagnostic):
        return [diagnostics]
    if isinstance(diagnostics, Mapping):
        if "diagnostics" in diagnostics:
            return _as_diagnostic_list(diagnostics["diagnostics"])
        raise TypeError("expected a Diagnostics payload or diagnostic list")
    result: List[Diagnostic] = []
    for item in diagnostics:
        if isinstance(item, Diagnostic):
            result.append(item)
        elif isinstance(item, Diagnostics):
            result.extend(item.diagnostics)
        elif isinstance(item, Mapping):
            result.append(Diagnostic.from_dict(item))
        else:
            raise TypeError("unsupported diagnostic value: {!r}".format(type(item)))
    return result


def _diagnostic_mapping(diagnostic: Any) -> Mapping[str, Any]:
    if isinstance(diagnostic, Diagnostic):
        return diagnostic.to_dict()
    if isinstance(diagnostic, Mapping):
        return diagnostic
    raise TypeError("expected a Diagnostic or mapping")


def content_key(diagnostic: Any, input_digest: Optional[str] = None) -> str:
    """Content-addressed identity of a diagnostic."""
    data = _diagnostic_mapping(diagnostic)
    identity: Dict[str, Any] = {"code": data["code"]}
    if input_digest is not None:
        identity["input_digest"] = input_digest
    location = data.get("location")
    if location is not None:
        if hasattr(location, "to_dict"):
            location = location.to_dict()
        identity["location"] = location
    return _sha256(canonical_json(identity))


def filter_by_artifacts(diagnostics: Any, artifacts: Iterable[str]) -> List[Diagnostic]:
    """Keep diagnostics whose location artifact is in ``artifacts``."""
    allowed = set(artifacts)
    kept: List[Diagnostic] = []
    for diagnostic in _as_diagnostic_list(diagnostics):
        location = diagnostic.location
        if location is not None and location.artifact in allowed:
            kept.append(diagnostic)
    return kept


def escalate_multiplicity(
    diagnostics: Any, input_digest: Optional[str] = None
) -> List[Diagnostic]:
    """Escalate severity one step per additional occurrence of the same content key."""
    items = _as_diagnostic_list(diagnostics)
    keys = [content_key(item, input_digest) for item in items]
    counts = Counter(keys)
    escalated: List[Diagnostic] = []
    for item, key in zip(items, keys):
        steps = counts[key] - 1
        index = _SEVERITY_ORDER.index(item.severity)
        severity = _SEVERITY_ORDER[
            min(len(_SEVERITY_ORDER) - 1, index + steps)
        ]
        escalated.append(
            item if severity == item.severity else replace(item, severity=severity)
        )
    return escalated


@dataclass(frozen=True)
class Baseline:
    keys: Dict[str, int] = field(default_factory=dict)
    schema_version: str = SCHEMA_VERSION

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Baseline":
        keys = data.get("keys") or {}
        if not isinstance(keys, Mapping):
            raise PreconoValidationError([ValidationError("/keys", "type")])
        return cls(
            keys={str(key): int(value) for key, value in keys.items()},
            schema_version=data.get("schema_version", SCHEMA_VERSION),
        )

    @classmethod
    def from_json(cls, payload: str) -> "Baseline":
        parsed = json.loads(payload)
        if not isinstance(parsed, dict):
            raise ValueError("Baseline JSON must be an object")
        return cls.from_dict(parsed)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "keys": dict(self.keys),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True)

    def _run_counts(
        self, diagnostics: Any, input_digest: Optional[str] = None
    ) -> Dict[str, int]:
        counts = Counter(
            content_key(item, input_digest)
            for item in _as_diagnostic_list(diagnostics)
        )
        return {key: counts[key] for key in sorted(counts)}

    def diff(
        self, diagnostics: Any, input_digest: Optional[str] = None
    ) -> Dict[str, Any]:
        counts = self._run_counts(diagnostics, input_digest)
        baseline_keys = set(self.keys)
        run_keys = set(counts)
        return {
            "new": sorted(run_keys - baseline_keys),
            "resolved": sorted(baseline_keys - run_keys),
            "unchanged": sorted(run_keys & baseline_keys),
            "counts": counts,
        }

    def update(
        self, diagnostics: Any, input_digest: Optional[str] = None
    ) -> "Baseline":
        counts = self._run_counts(diagnostics, input_digest)
        return Baseline(keys=counts, schema_version=SCHEMA_VERSION)


def attestation(
    diagnostics: Any,
    tool: Mapping[str, Any],
    input_digest: str,
) -> Dict[str, Any]:
    """Build an in-toto Statement attesting to a Diagnostics payload."""
    if isinstance(diagnostics, Diagnostics):
        model = diagnostics
    elif isinstance(diagnostics, Mapping):
        model = Diagnostics.from_dict(diagnostics)
    else:
        model = Diagnostics(diagnostics=_as_diagnostic_list(diagnostics))
    payload_digest = _sha256(canonical_json(model.to_dict()))
    keys = sorted(content_key(item) for item in model.diagnostics)
    return {
        "_type": "https://in-toto.io/Statement/v1",
        "subject": [
            {
                "name": "precono-diagnostics",
                "digest": {"sha256": payload_digest},
            }
        ],
        "predicateType": "https://precono.org/attestation/v1",
        "predicate": {
            "tool": dict(tool),
            "schema_version": SCHEMA_VERSION,
            "input_digest": {"algorithm": "sha256", "value": input_digest},
            "diagnostic_count": len(model.diagnostics),
            "content_keys": keys,
        },
    }
