"""Precono — shared diagnostics and logging-channel data model for multi-library toolchains."""

from .agent import to_agent_context
from .canonical_json import canonical_json
from .channel import Channel
from .ci_outputs import (
    to_checkstyle,
    to_codeclimate,
    to_github_annotations,
    to_junit,
)
from .classification import (
    REDACTED,
    SinkPolicy,
    classification_rank,
    effective_classification,
    most_restrictive_classification,
    redact_fields,
    redact_message,
    redact_value,
    resolve_classification,
    restrict_for_sink,
    restrict_sinks,
)
from .derived import (
    Baseline,
    attestation,
    content_key,
    escalate_multiplicity,
    filter_by_artifacts,
)
from .diagnostic import Diagnostic
from .diagnostics import Diagnostics
from .enums import (
    APPLICABILITIES,
    CLASSIFICATIONS,
    LEVELS,
    SEVERITIES,
    STATUSES,
)
from .exceptions import PreconoValidationError
from .federation import negotiate_schema, profile_trust
from .fixes import apply_fixes
from .location import Location
from .log_event import LogEvent
from .migrate import migrate
from .policy import (
    FilterRule,
    RoutingRule,
    apply_policy,
    evaluate_policy,
    parse_filter,
    parse_policy,
    parse_routing,
)
from .position import Position
from .projections import to_lsp, to_lsp_code_actions, to_otlp, to_sarif
from .range import Range
from .registry import Registry, describe_profile, profile_digest
from .related import RelatedDiagnostic
from .sarif import from_sarif
from .schema import enum_values
from .stream import (
    correlation_id_from_env,
    decode_stream,
    encode_stream,
    sink_from_env,
)
from .stream_envelope import StreamEnvelope
from .validation import validate, validate_profile, validate_with_registry
from .validation_error import ValidationError
from .version import SCHEMA_VERSION, VERSION

__version__ = VERSION

__all__ = [
    "APPLICABILITIES",
    "Baseline",
    "CLASSIFICATIONS",
    "Channel",
    "Diagnostic",
    "Diagnostics",
    "FilterRule",
    "LEVELS",
    "Location",
    "LogEvent",
    "Position",
    "PreconoValidationError",
    "REDACTED",
    "Range",
    "Registry",
    "RelatedDiagnostic",
    "RoutingRule",
    "SCHEMA_VERSION",
    "SEVERITIES",
    "STATUSES",
    "SinkPolicy",
    "StreamEnvelope",
    "ValidationError",
    "VERSION",
    "apply_fixes",
    "apply_policy",
    "attestation",
    "canonical_json",
    "classification_rank",
    "content_key",
    "correlation_id_from_env",
    "decode_stream",
    "describe_profile",
    "effective_classification",
    "encode_stream",
    "enum_values",
    "escalate_multiplicity",
    "evaluate_policy",
    "filter_by_artifacts",
    "from_sarif",
    "migrate",
    "most_restrictive_classification",
    "negotiate_schema",
    "parse_filter",
    "parse_policy",
    "parse_routing",
    "profile_digest",
    "profile_trust",
    "redact_fields",
    "redact_message",
    "redact_value",
    "resolve_classification",
    "restrict_for_sink",
    "restrict_sinks",
    "sink_from_env",
    "to_agent_context",
    "to_checkstyle",
    "to_codeclimate",
    "to_github_annotations",
    "to_junit",
    "to_lsp",
    "to_lsp_code_actions",
    "to_otlp",
    "to_sarif",
    "validate",
    "validate_profile",
    "validate_with_registry",
]
