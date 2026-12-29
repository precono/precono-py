"""Shared Precono enum vocabularies, loaded from the schema repository."""

from typing import Tuple

from .schema import enum_values

SEVERITIES: Tuple[str, ...] = enum_values("severity")
LEVELS: Tuple[str, ...] = enum_values("level")
STATUSES: Tuple[str, ...] = enum_values("status")
CLASSIFICATIONS: Tuple[str, ...] = enum_values("classification")
APPLICABILITIES: Tuple[str, ...] = enum_values("applicability")
