# Precono Python runtime

Python runtime for **Precono** — the shared core data model for harmonized
diagnostics and logging channels across the Metanorma stack.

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
    "code": "RELATON_PARSE_ERROR",
    "severity": "error",
    "message": "Unexpected token at line 1",
    "source": "relaton",
})
diagnostic.schema_version          # "0.1.0"
diagnostic.to_dict()               # includes schema_version
diagnostic.to_json()

validate("diagnostic", {"code": "RELATON_PARSE_ERROR", "severity": "critical",
                        "message": "m", "source": "relaton"})
# [ValidationError(pointer='/severity', keyword='enum', message=None)]
```

Models: `Diagnostic`, `Location`, `Span`, `RelatedDiagnostic`, `Channel`,
`LogEvent`, `Diagnostics` (frozen dataclasses). Unknown top-level fields are
preserved in `unmapped` and written back at the top level on serialization.

Validation API: `validate(target, value)`, `validate_profile(profile)`,
`validate_with_registry(target, value, profiles)`, `Registry(profiles)`.
Shared enum vocabularies: `SEVERITIES`, `LEVELS`, `STATUSES`.

## Tests

```sh
git submodule update --init
python3 -m pytest -q
```

## License

MIT
