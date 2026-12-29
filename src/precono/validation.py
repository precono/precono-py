"""Schema-driven validation for Precono messages and profiles."""

import re
from typing import Any, Dict, List, Mapping, Sequence

from .schema import document_for, resolve_ref
from .validation_error import ValidationError

_DATE_TIME = re.compile(
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt][0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(\.[0-9]+)?([Zz]|[+-][0-9]{2}:[0-9]{2})$"
)
_EXTENSION_KEY = re.compile(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")


def is_json_type(schema_type: Any, value: Any) -> bool:
    """True when ``value`` matches the JSON type named ``schema_type``."""
    if schema_type == "object":
        return isinstance(value, dict)
    if schema_type == "array":
        return isinstance(value, list)
    if schema_type == "string":
        return isinstance(value, str)
    if schema_type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if schema_type == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if schema_type == "boolean":
        return isinstance(value, bool)
    if schema_type == "null":
        return value is None
    return True


def _resolve_fragment(root: Any, ref: str) -> Any:
    node = root
    for token in ref[len("#"):].split("/"):
        if not token:
            continue
        token = token.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, Mapping) or token not in node:
            return None
        node = node[token]
    return node


def _validate_node(
    schema: Any, value: Any, pointer: str = "", root: Any = None
) -> List[ValidationError]:
    if schema is None or schema is True or not isinstance(schema, Mapping):
        return []
    if "$ref" in schema:
        ref = schema["$ref"]
        if ref.startswith("#"):
            return _validate_node(_resolve_fragment(root, ref), value, pointer, root)
        referenced = resolve_ref(ref)
        return _validate_node(referenced, value, pointer, referenced)

    errors: List[ValidationError] = []
    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(is_json_type(schema_type, value) for schema_type in types):
            return [ValidationError(pointer, "type")]

    if "enum" in schema and value not in schema["enum"]:
        errors.append(ValidationError(pointer, "enum"))

    if isinstance(value, dict):
        errors.extend(_validate_object(schema, value, pointer, root))

    if isinstance(value, list) and isinstance(schema.get("items"), Mapping):
        for index, item in enumerate(value):
            errors.extend(
                _validate_node(schema["items"], item, "{}/{}".format(pointer, index), root)
            )

    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(ValidationError(pointer, "minLength"))
        if "pattern" in schema and re.search(schema["pattern"], value) is None:
            errors.append(ValidationError(pointer, "pattern"))
        if schema.get("format") == "date-time" and _DATE_TIME.match(value) is None:
            errors.append(ValidationError(pointer, "format"))

    if (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and "minimum" in schema
        and value < schema["minimum"]
    ):
        errors.append(ValidationError(pointer, "minimum"))

    return errors


def _validate_object(
    schema: Mapping, value: Mapping, pointer: str, root: Any = None
) -> List[ValidationError]:
    errors: List[ValidationError] = []
    if "minProperties" in schema and len(value) < schema["minProperties"]:
        errors.append(ValidationError(pointer, "minProperties"))

    for prop in schema.get("required", []):
        if prop not in value:
            errors.append(ValidationError("{}/{}".format(pointer, prop), "required"))

    properties = schema.get("properties", {})
    for prop, sub_schema in properties.items():
        if prop in value:
            errors.extend(
                _validate_node(sub_schema, value[prop], "{}/{}".format(pointer, prop), root)
            )

    extra = schema.get("additionalProperties")
    if extra is False or isinstance(extra, Mapping):
        for key, sub_value in value.items():
            if key in properties:
                continue
            if extra is False:
                errors.append(
                    ValidationError("{}/{}".format(pointer, key), "additionalProperties")
                )
            else:
                errors.extend(
                    _validate_node(extra, sub_value, "{}/{}".format(pointer, key), root)
                )
    return errors


def validate(target: str, value: Any) -> List[ValidationError]:
    """Validate a JSON-shaped value against the schema for ``target``."""
    document = document_for(target)
    return _validate_node(document, value, "", document)


def _profile_lint(profile: Mapping) -> List[ValidationError]:
    errors: List[ValidationError] = []
    name = profile.get("profile")
    source = profile.get("source")
    prefixes = list(profile.get("code_prefixes") or []) + [
        "{}_".format(str(source).upper())
    ]

    codes = profile.get("codes")
    if isinstance(codes, Mapping):
        for code in codes:
            if not any(code.startswith(prefix) for prefix in prefixes):
                errors.append(ValidationError("/codes/{}".format(code), "namespace"))

    extensions = profile.get("extensions")
    if isinstance(extensions, Mapping):
        for key in extensions:
            namespaced = isinstance(name, str) and re.match(
                r"^{}\.[a-z][a-z0-9_]*$".format(re.escape(name)), key
            )
            if not namespaced:
                errors.append(ValidationError("/extensions/{}".format(key), "namespace"))

    for index, channel in enumerate(profile.get("channels") or []):
        if not isinstance(channel, Mapping):
            continue
        channel_name = channel.get("name")
        if isinstance(channel_name, str):
            first = channel_name.split(".")[0]
            if first not in (source, name):
                errors.append(
                    ValidationError("/channels/{}/name".format(index), "namespace")
                )
        if "source" in channel and channel.get("source") != source:
            errors.append(
                ValidationError("/channels/{}/source".format(index), "const")
            )
    return errors


def validate_profile(profile: Any) -> List[ValidationError]:
    """Validate a profile fragment: metaschema plus namespace ownership lint."""
    if not isinstance(profile, dict):
        return [ValidationError("", "type")]
    errors = validate("profile", profile)
    errors.extend(_profile_lint(profile))
    return errors


def _extension_errors(
    fields: Mapping, pointer: str, extensions: Mapping
) -> List[ValidationError]:
    """Check namespaced extension fields against the merged declarations."""
    errors: List[ValidationError] = []
    for key, item in fields.items():
        if not isinstance(key, str) or _EXTENSION_KEY.match(key) is None:
            continue
        declaration = extensions.get(key)
        if declaration is None:
            errors.append(
                ValidationError(
                    "{}/{}".format(pointer, key), "undeclared_extension"
                )
            )
        else:
            declared_type = (
                declaration.get("type")
                if isinstance(declaration, Mapping)
                else None
            )
            if not is_json_type(declared_type, item):
                errors.append(
                    ValidationError("{}/{}".format(pointer, key), "type")
                )
    return errors


def _registry_errors(
    target: str, value: Any, profiles: Sequence[Any]
) -> List[ValidationError]:
    errors: List[ValidationError] = []
    if target != "diagnostic" or not isinstance(value, dict):
        return errors

    by_source: Dict[str, Mapping] = {}
    extensions: Dict[str, Any] = {}
    for profile in profiles or []:
        if not isinstance(profile, Mapping):
            continue
        source = profile.get("source")
        if source is not None:
            by_source[source] = profile
        declared = profile.get("extensions")
        if isinstance(declared, Mapping):
            extensions.update(declared)

    source = value.get("source")
    profile = by_source.get(source)
    if profile is None:
        errors.append(ValidationError("/source", "unregistered_source"))
    else:
        prefixes = list(profile.get("code_prefixes") or []) + [
            "{}_".format(str(source).upper())
        ]
        code = value.get("code")
        if isinstance(code, str) and not any(
            code.startswith(prefix) for prefix in prefixes
        ):
            errors.append(ValidationError("/code", "namespace"))

    metadata = value.get("metadata")
    if isinstance(metadata, Mapping):
        errors.extend(_extension_errors(metadata, "/metadata", extensions))

    location = value.get("location")
    if isinstance(location, Mapping):
        errors.extend(_extension_errors(location, "/location", extensions))
    return errors


def validate_with_registry(
    target: str, value: Any, profiles: Sequence[Any]
) -> List[ValidationError]:
    """Validate a message against a list of registered profile fragments."""
    errors = validate(target, value)
    errors.extend(_registry_errors(target, value, profiles))
    return errors
