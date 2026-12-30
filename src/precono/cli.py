"""Command-line interface for the Precono Python runtime."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, List, Mapping, Optional, Sequence

from .canonical_json import canonical_json
from .diagnostic import Diagnostic
from .diagnostics import Diagnostics
from .fixes import apply_fixes
from .migrate import migrate
from .schema import schema_target_names, schema_target_text
from .version import VERSION
from .validation import (
    detect_message_target,
    validate,
    validate_profile,
    validate_with_registry,
)
from .validation_error import ValidationError

EXIT_OK = 0
EXIT_INVALID = 1
EXIT_USAGE = 2

_REGISTRY_KEYWORDS = frozenset(
    {
        "namespace",
        "unregistered_source",
        "undeclared_extension",
        "unknown_code",
        "deprecated_code",
        "const",
    }
)


class _ParseError(Exception):
    def __init__(self, path: str, message: str) -> None:
        super().__init__("{}: {}".format(path, message))
        self.path = path
        self.message = message


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="precono",
        description="Precono diagnostics and logging-channel runtime.",
    )
    parser.add_argument(
        "--version", action="version", version=VERSION, help="Print the version."
    )
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("version", help="Print the version.")

    schema_parser = subparsers.add_parser(
        "schema", help="List schema targets or print one embedded schema."
    )
    schema_parser.add_argument("name", nargs="?", metavar="NAME")

    validate_parser = subparsers.add_parser(
        "validate", help="Validate JSON / JSONL message files."
    )
    validate_parser.add_argument(
        "--profile", action="append", default=[], metavar="FILE"
    )
    validate_parser.add_argument(
        "--registry", action="append", default=[], metavar="FILE"
    )
    validate_parser.add_argument("--strict", action="store_true")
    validate_parser.add_argument("files", nargs="+", metavar="FILE")

    canonicalize_parser = subparsers.add_parser(
        "canonicalize", help="Print the RFC 8785 canonical JSON of a file."
    )
    canonicalize_parser.add_argument("file", metavar="FILE")

    collect_parser = subparsers.add_parser(
        "collect", help="Merge diagnostics from input files into one payload."
    )
    collect_parser.add_argument("--merge", action="store_true")
    collect_parser.add_argument(
        "--profile", action="append", default=[], metavar="FILE"
    )
    collect_parser.add_argument(
        "--registry", action="append", default=[], metavar="FILE"
    )
    collect_parser.add_argument("--strict", action="store_true")
    collect_parser.add_argument("--output", metavar="FILE")
    collect_parser.add_argument("files", nargs="+", metavar="FILE")

    fix_parser = subparsers.add_parser(
        "fix", help="Apply machine-applicable diagnostic fixes to artifact files."
    )
    fix_parser.add_argument("--unsafe", action="store_true")
    fix_parser.add_argument("--in-place", action="store_true")
    fix_parser.add_argument("diagnostics_file", metavar="DIAGNOSTICS_FILE")
    fix_parser.add_argument("artifacts", nargs="+", metavar="ARTIFACT_FILE")

    migrate_parser = subparsers.add_parser(
        "migrate", help="Migrate a Precono document to the current schema version."
    )
    migrate_parser.add_argument("file", metavar="FILE")
    return parser


def _read_text(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")


def _parse_json_document(path: str, text: str) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise _ParseError(path, "invalid JSON: {}".format(exc))


def _load_documents(path: str) -> List[Any]:
    text = _read_text(path)
    if not text.strip():
        return []
    try:
        whole = json.loads(text)
        parsed_whole = True
    except json.JSONDecodeError:
        whole = None
        parsed_whole = False
    documents: List[Any] = []
    if parsed_whole:
        if isinstance(whole, list):
            documents.extend(whole)
        else:
            documents.append(whole)
        return documents
    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise _ParseError(
                path, "line {}: invalid JSON: {}".format(line_number, exc)
            )
        if isinstance(value, list):
            documents.extend(value)
        else:
            documents.append(value)
    return documents


def _collect_profiles(paths: Sequence[str], registry: bool = False) -> List[Any]:
    profiles: List[Any] = []
    for path in paths:
        text = _read_text(path)
        document = _parse_json_document(path, text)
        if isinstance(document, list):
            profiles.extend(document)
        elif isinstance(document, Mapping):
            if isinstance(document.get("profiles"), list):
                profiles.extend(document["profiles"])
            elif "profile" in document and "source" in document:
                profiles.append(document)
            elif registry:
                profiles.append(document)
            else:
                raise _ParseError(path, "not a profile document")
        else:
            raise _ParseError(path, "not a profile document")
    return profiles


_ENVELOPE_EXCLUDED_KEYS = ("diagnostics", "code", "severity", "name", "level", "source")


def _detect_document_target(document: Any) -> Optional[str]:
    if not isinstance(document, Mapping):
        return None
    if isinstance(document.get("message"), Mapping) and not any(
        key in document for key in _ENVELOPE_EXCLUDED_KEYS
    ):
        return "stream_envelope"
    message_target = detect_message_target(document)
    if message_target is not None:
        return message_target
    if "tool" in document or "input_digest" in document:
        return "provenance"
    if any(
        key in document
        for key in (
            "filter",
            "routing",
            "escalations",
            "suppressions",
            "sampling",
            "budget",
        )
    ):
        return "policy"
    return None


def _dedupe(errors: Sequence[ValidationError]) -> List[ValidationError]:
    seen = set()
    unique: List[ValidationError] = []
    for error in errors:
        marker = (error.pointer, error.keyword)
        if marker in seen:
            continue
        seen.add(marker)
        unique.append(error)
    return unique


def _validate_document(
    target: str,
    document: Any,
    profiles: Sequence[Any],
    strict: bool,
) -> List[ValidationError]:
    if target == "stream_envelope":
        errors = list(validate("stream_envelope", document))
        if profiles and isinstance(document, Mapping):
            message = document.get("message")
            if isinstance(message, Mapping):
                message_target = detect_message_target(message)
                if message_target is not None:
                    for error in validate_with_registry(
                        message_target, message, profiles, strict=strict
                    ):
                        if error.keyword in _REGISTRY_KEYWORDS:
                            errors.append(
                                ValidationError(
                                    "/message" + error.pointer,
                                    error.keyword,
                                    error.message,
                                )
                            )
        return _dedupe(errors)
    if profiles:
        return _dedupe(
            validate_with_registry(target, document, profiles, strict=strict)
        )
    return _dedupe(validate(target, document))


def _report_errors(path: str, errors: Sequence[ValidationError]) -> None:
    for error in errors:
        print(
            "{}: {} [{}]".format(
                path, error.pointer if error.pointer else "/", error.keyword
            )
        )


def _validate_profiles(profiles: Sequence[Any]) -> List[ValidationError]:
    errors: List[ValidationError] = []
    for profile in profiles:
        errors.extend(validate_profile(profile))
    return errors


def _extract_diagnostics(document: Any, target: str) -> List[Diagnostic]:
    if target == "stream_envelope":
        message = document["message"]
        message_target = detect_message_target(message)
        if message_target is None:
            return []
        return _extract_diagnostics(message, message_target)
    if target == "diagnostics":
        return [Diagnostic.from_dict(item) for item in document["diagnostics"]]
    if target == "diagnostic":
        return [Diagnostic.from_dict(document)]
    return []


def _command_validate(args: argparse.Namespace) -> int:
    profiles = _collect_profiles(args.profile) + _collect_profiles(
        args.registry, registry=True
    )
    profile_errors = _validate_profiles(profiles)
    if profile_errors:
        _report_errors("--profile", profile_errors)
        return EXIT_INVALID
    failed = False
    try:
        for path in args.files:
            for document in _load_documents(path):
                target = _detect_document_target(document)
                if target is None:
                    _report_errors(path, [ValidationError("", "type")])
                    failed = True
                    continue
                errors = _validate_document(target, document, profiles, args.strict)
                if errors:
                    _report_errors(path, errors)
                    failed = True
    except _ParseError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_INVALID
    return EXIT_INVALID if failed else EXIT_OK


def _command_canonicalize(args: argparse.Namespace) -> int:
    text = _read_text(args.file)
    try:
        document = json.loads(text)
    except json.JSONDecodeError as exc:
        print("{}: invalid JSON: {}".format(args.file, exc), file=sys.stderr)
        return EXIT_INVALID
    sys.stdout.write(canonical_json(document) + "\n")
    return EXIT_OK


def _command_collect(args: argparse.Namespace) -> int:
    if not args.merge:
        print("precono collect: --merge is required", file=sys.stderr)
        return EXIT_USAGE
    profiles = _collect_profiles(args.profile) + _collect_profiles(
        args.registry, registry=True
    )
    profile_errors = _validate_profiles(profiles)
    if profile_errors:
        _report_errors("--profile", profile_errors)
        return EXIT_INVALID
    diagnostics: List[Diagnostic] = []
    try:
        for path in args.files:
            for document in _load_documents(path):
                target = _detect_document_target(document)
                if target is None:
                    _report_errors(path, [ValidationError("", "type")])
                    return EXIT_INVALID
                errors = _validate_document(target, document, profiles, args.strict)
                if errors:
                    _report_errors(path, errors)
                    return EXIT_INVALID
                diagnostics.extend(_extract_diagnostics(document, target))
    except _ParseError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_INVALID
    payload = Diagnostics(diagnostics=diagnostics)
    encoded = json.dumps(payload.to_dict(), indent=2, ensure_ascii=False) + "\n"
    if args.output:
        Path(args.output).write_text(encoded, encoding="utf-8")
    else:
        sys.stdout.write(encoded)
    return EXIT_OK


def _command_fix(args: argparse.Namespace) -> int:
    text = _read_text(args.diagnostics_file)
    try:
        document = json.loads(text)
    except json.JSONDecodeError as exc:
        raise _ParseError(
            args.diagnostics_file, "invalid JSON: {}".format(exc)
        )
    if isinstance(document, list):
        diagnostics = document
    elif isinstance(document, Mapping) and isinstance(
        document.get("diagnostics"), list
    ):
        diagnostics = document["diagnostics"]
    else:
        raise _ParseError(
            args.diagnostics_file,
            "expected a Diagnostics payload or a JSON array of diagnostics",
        )
    sources: dict = {}
    for path in args.artifacts:
        try:
            sources[path] = _read_text(path)
        except UnicodeDecodeError as exc:
            print("precono: {}: {}".format(path, exc), file=sys.stderr)
            return EXIT_USAGE
    result = apply_fixes(sources, diagnostics, unsafe=args.unsafe)
    if args.in_place:
        for path, original in sources.items():
            updated = result["sources"][path]
            if updated != original:
                Path(path).write_text(updated, encoding="utf-8")
    sys.stdout.write(canonical_json(result) + "\n")
    return EXIT_OK


def _command_migrate(args: argparse.Namespace) -> int:
    text = _read_text(args.file)
    try:
        document = json.loads(text)
    except json.JSONDecodeError as exc:
        print("{}: invalid JSON: {}".format(args.file, exc), file=sys.stderr)
        return EXIT_INVALID
    sys.stdout.write(canonical_json(migrate(document)) + "\n")
    return EXIT_OK


def _command_schema(args: argparse.Namespace) -> int:
    names = schema_target_names()
    if args.name is None:
        sys.stdout.write("\n".join(names) + "\n")
        return EXIT_OK
    if args.name not in names:
        print(
            "precono schema: unknown schema target {!r}".format(args.name),
            file=sys.stderr,
        )
        print("available: " + ", ".join(names), file=sys.stderr)
        return EXIT_USAGE
    text = schema_target_text(args.name)
    sys.stdout.write(text if text.endswith("\n") else text + "\n")
    return EXIT_OK


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        code = exc.code
        return code if isinstance(code, int) else EXIT_USAGE
    if args.command is None:
        parser.print_usage(sys.stderr)
        return EXIT_USAGE
    try:
        if args.command == "validate":
            return _command_validate(args)
        if args.command == "canonicalize":
            return _command_canonicalize(args)
        if args.command == "collect":
            return _command_collect(args)
        if args.command == "fix":
            return _command_fix(args)
        if args.command == "migrate":
            return _command_migrate(args)
        if args.command == "schema":
            return _command_schema(args)
        if args.command == "version":
            sys.stdout.write(VERSION + "\n")
            return EXIT_OK
    except _ParseError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_INVALID
    except OSError as exc:
        print("precono: {}".format(exc), file=sys.stderr)
        return EXIT_USAGE
    print("precono: unknown command {!r}".format(args.command), file=sys.stderr)
    return EXIT_USAGE
