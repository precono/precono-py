# Precono Python runtime

Python runtime for **Precono** — the shared core data model for harmonized
diagnostics and logging channels in multi-library toolchains.

Stdlib only: `dataclasses`, `json`, `re`.

## Layout

| Path | Purpose |
|---|---|
| `src/precono/` | The `precono` package: models, validation, schema loader, registry. |
| `precono-schema/` | Submodule: the single source of truth JSON Schema (`precono/precono-schema`). |
| `testsuite/` | Submodule: shared cross-runtime conformance vectors (`precono/precono-testsuite`). |
| `tests/` | Pytest suite: runs the shared conformance vectors plus model tests. |

## Usage

```python
from precono import Diagnostic, validate

diagnostic = Diagnostic.from_dict({
    "code": "ACME_PARSE_ERROR",
    "severity": "error",
    "message": "Unexpected token at line 1",
    "source": "acme",
})
diagnostic.schema_version          # "0.2.0"
diagnostic.to_dict()               # includes schema_version
diagnostic.to_json()

validate("diagnostic", {"code": "ACME_PARSE_ERROR", "severity": "critical",
                        "message": "m", "source": "acme"})
# [ValidationError(pointer='/severity', keyword='enum', message=None)]
```

Models: `Diagnostic`, `Location` (`Position`, `Range`), `RelatedDiagnostic`, `Channel`,
`LogEvent`, `Diagnostics` (frozen dataclasses). Unknown top-level fields are
preserved in `unmapped` and written back at the top level on serialization.

Validation API: `validate(target, value)`, `validate_profile(profile)`,
`validate_with_registry(target, value, profiles)`, `Registry(profiles)`.
Shared enum vocabularies: `SEVERITIES`, `LEVELS`, `STATUSES`.

JSONL streams: `Diagnostics.to_jsonl(value)` accepts a `Diagnostics`
collection, a single `Diagnostic` (or mapping), or an iterable of `Diagnostic`
/ mappings and emits one canonical (RFC 8785) JSON object per LF-terminated
line; `Diagnostics.from_jsonl(payload)` returns a list of `Diagnostic`, ignoring
blank lines and parsing each line with `Diagnostic.from_json` semantics.
`LogEvent.to_jsonl(events)` / `LogEvent.from_jsonl(payload)` provide the same
for log-event streams.

## Tests

```sh
git submodule update --init
python3 -m pytest -q
```

## Packaging and distribution

```sh
python -m build   # builds dist/precono-<version>.tar.gz and precono-<version>-py3-none-any.whl
```

The wheel is pure Python (`py3-none-any`) and bundles the JSON Schema contract
from the `precono-schema/` submodule as `precono/_schema/`, so an installed
wheel validates messages with no external files. The sdist carries the source,
the schema and the shared conformance testsuite.

CI builds the sdist and wheel on every change, checks that the wheel contains
`precono/_schema/`, runs the test suite against the installed wheel in a clean
venv, and uploads both files as the `precono-python-dist` artifact. The Release
workflow (`.github/workflows/release.yml`) rebuilds the distributions and
publishes them to PyPI via
[Trusted Publishing](https://docs.pypi.org/trusted-publishers/) (OIDC, no
password or API token) from the `release` environment.

## License

MIT


## Schema 0.2

- `Location` is an abstract, platform-neutral locator: `artifact` (RFC 3986 URI
  reference), `range` of `Position`s (`offset` 0-based Unicode scalar values;
  `line`/`column` 1-based), `pointer` and `pointer_scheme`, `symbol`, `context`,
  plus namespaced extension attributes preserved in `Location.unmapped`.
- JSON-LD keywords `@context`, `@type`, `@id` are accepted as first-class
  fields (`jsonld_context`, `jsonld_type`, `jsonld_id`).
- `precono.canonical_json(value)` implements RFC 8785 (JCS).
