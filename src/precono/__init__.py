"""Precono — shared diagnostics and logging-channel data model for multi-library toolchains."""

from .canonical_json import canonical_json
from .channel import Channel
from .diagnostic import Diagnostic
from .diagnostics import Diagnostics
from .enums import LEVELS, SEVERITIES, STATUSES
from .exceptions import PreconoValidationError
from .location import Location
from .log_event import LogEvent
from .position import Position
from .range import Range
from .registry import Registry
from .related import RelatedDiagnostic
from .schema import enum_values
from .validation import validate, validate_profile, validate_with_registry
from .validation_error import ValidationError
from .version import SCHEMA_VERSION, VERSION

__version__ = VERSION

__all__ = [
    "Channel",
    "Diagnostic",
    "Diagnostics",
    "LEVELS",
    "Location",
    "LogEvent",
    "Position",
    "Range",
    "PreconoValidationError",
    "Registry",
    "RelatedDiagnostic",
    "SCHEMA_VERSION",
    "SEVERITIES",
    "STATUSES",
    "ValidationError",
    "VERSION",
    "canonical_json",
    "enum_values",
    "validate",
    "validate_profile",
    "validate_with_registry",
]
