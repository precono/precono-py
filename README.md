# Precono Python runtime

Python runtime for **Precono** — the shared core data model for harmonized
diagnostics and logging channels in multi-library toolchains.

Validation and RFC 8785 canonicalization are provided by the Rust `precono` core through a PyO3 extension (`precono._native`). The Python package provides the idiomatic model, projection, policy and CLI adapters.

The Python runtime claims the `core` conformance class.

## Layout

| Path | Purpose |
|---|---|
| `src/precono/` | The `precono` package: models, schema loader, registry, projections, policy, classification, stream helpers, CLI. |
| `rust/` | PyO3 extension crate (`precono-native`) binding the Rust `precono` core: validation, profile lint, canonical JSON, schema access. |
| `precono-schema/` | Submodule: the single source of truth JSON Schema (`precono/precono-schema`). |
| `testsuite/` | Submodule: shared cross-runtime conformance vectors (`precono/precono-testsuite`). |
| `tests/` | Pytest suite: runs the shared conformance vectors plus model/API tests. |

## Usage

```python
from precono import Diagnostic, validate

diagnostic = Diagnostic.from_dict({
    "code": "ACME_PARSE_ERROR",
    "severity": "error",
    "message": "Unexpected token at line 1",
    "source": "acme",
})
diagnostic.schema_version          # "0.3.0"
diagnostic.to_dict()               # includes schema_version
diagnostic.to_json()

validate("diagnostic", {"code": "ACME_PARSE_ERROR", "severity": "critical",
                        "message": "m", "source": "acme"})
# [ValidationError(pointer='/severity', keyword='enum', message=None)]
```

Models: `Diagnostic`, `Location` (`Position`, `Range`), `RelatedDiagnostic`,
`Channel`, `LogEvent`, `Diagnostics`, `StreamEnvelope` (frozen dataclasses).
Unknown top-level fields are preserved in `unmapped` and written back at the
top level on serialization. Unknown fields inside declared objects stay inside
their attribute.

New in schema 0.3.0, all first-class declared attributes (never `unmapped`,
preserved on parse and written on serialize):

- `Diagnostic.fix` (object) and `Diagnostic.classification` (string)
- `Channel.classification` and `LogEvent.classification`
- `Diagnostics.provenance` (object)

Unknown fields *inside* `fix` or `provenance` stay inside that attribute.

Validation API: `validate(target, value)`, `validate_profile(profile)`,
`validate_with_registry(target, value, profiles, strict=False)`,
`Registry(profiles)`. Targets: `diagnostic`, `location`, `channel`, `log_event`,
`diagnostics`, `provenance`, `stream_envelope`, `policy`. The validator supports
the `maximum` keyword; validating a `stream_envelope` validates the envelope and
dispatches `message` to its target at `/message/<pointer>`.
Shared enum vocabularies: `SEVERITIES`, `LEVELS`, `STATUSES`,
`CLASSIFICATIONS`, `APPLICABILITIES`.

### Profiles and registry contracts

```python
from precono import Registry, describe_profile, profile_digest

registry = Registry([profile])
registry.sources(); registry.codes(); registry.extensions(); registry.channels()
registry.resolve_code("ACME_LEGACY")        # canonical code key or None
registry.describe_profile(profile)          # same as describe_profile(profile)
registry.validate("diagnostic", message, strict=True)
profile_digest(profile)                     # SHA-256 of canonical JSON minus signature
```

`describe_profile(profile)` returns `{profile, profile_version, source,
schema_version, codes, channels, extensions, code_prefixes}`. Strict registry
validation flags `/code` `unknown_code` and `/code` `deprecated_code` for
diagnostics whose source profile declares a non-empty `codes` map (aliases
resolve to their canonical entry).

### Policy

```python
from precono import (
    parse_filter, parse_routing, parse_policy,
    evaluate_policy, apply_policy,
)

parse_filter("relaton.*=warn,metanorma.compile=debug")
parse_routing("metanorma.validate=>sarif://,*=>otlp://")
policy = parse_policy({"schema_version": "0.3.0", "filter": "*=warn"})
evaluate_policy(policy, message, "2026-12-29T00:00:00Z")
# {"emit": True, "sinks": [], "severity": "warning", "reason": None}
apply_policy(policy, messages, "2026-12-29T00:00:00Z")
```

Selectors are dot-segment selectors with `*` wildcards; most specific matches
win (ties: last). Evaluation order is filter → suppression → sampling, with the
emit budget applied in `apply_policy`.

### Derived computations

```python
from precono import (
    Baseline, attestation, content_key, escalate_multiplicity,
    filter_by_artifacts,
)

content_key(diagnostic, input_digest=None)
filter_by_artifacts(diagnostics, ["file:///work/a.adoc"])
baseline = Baseline.from_json(text)         # Baseline#to_json / to_dict
baseline.diff(diagnostics, input_digest=None)
baseline.update(diagnostics, input_digest=None)  # -> new Baseline
escalate_multiplicity(diagnostics, input_digest=None)
attestation(diagnostics, {"name": "acme", "version": "1.2.3"}, input_digest)
```

### Projections

```python
from precono import to_sarif, to_lsp, to_lsp_code_actions, to_otlp

to_sarif(diagnostics)                        # SARIF 2.1.0
to_lsp(diagnostics, documents={})            # LSP 3.17 Diagnostic list
to_lsp_code_actions(diagnostics, documents={})  # LSP quickfix code actions
to_otlp(diagnostics)                         # OTLP JSON logs
```

Each function accepts a `Diagnostics` model or a JSON payload mapping.

### Classification and redaction

```python
from precono import (
    SinkPolicy, classification_rank, effective_classification,
    most_restrictive_classification, redact_fields, redact_message,
    redact_value, restrict_for_sink, restrict_sinks,
)

most_restrictive_classification("public", "secret", "internal")  # "secret"
redact_value(value, "secret", "internal")   # "[redacted]"
redact_message(diagnostic, "internal", profiles=[profile])
restrict_for_sink(diagnostic, "internal", profiles=[profile])
restrict_sinks(["jsonl://stdout", "secure://vault"], diagnostic,
               {"jsonl://stdout": "public", "secure://vault": "secret"})
SinkPolicy(max_classification="internal").allows(diagnostic)
```

Labels are ordered `public < internal < private < secret`; the most restrictive
label in scope wins. `redact_message` replaces content whose classification
(including profile-declared extension and channel classifications) exceeds the
maximum label with `"[redacted]"`.

### Stream helpers

```python
from precono import (
    StreamEnvelope, encode_stream, decode_stream,
    sink_from_env, correlation_id_from_env,
)

encoded = encode_stream(
    messages,
    process={"pid": 42, "runtime": "python"},
    correlation_id="corr-1",
    timestamp="2026-12-29T02:00:00Z",
    start_seq=0,
)
envelopes = decode_stream(encoded)              # list of StreamEnvelope
sink_from_env(os.environ)                       # PRECONO_ENDPOINT / PRECONO_SINK / jsonl://stdout
correlation_id_from_env(os.environ)             # explicit id or W3C traceparent trace-id
```

JSONL helpers from 0.2 remain: `Diagnostics.to_jsonl(value)` accepts a
`Diagnostics` collection, a single `Diagnostic` (or mapping), or an iterable of
`Diagnostic` / mappings and emits one canonical (RFC 8785) JSON object per
LF-terminated line; `Diagnostics.from_jsonl(payload)` returns a list of
`Diagnostic`, ignoring blank lines and parsing each line with
`Diagnostic.from_json` semantics. `LogEvent.to_jsonl(events)` /
`LogEvent.from_jsonl(payload)` provide the same for log-event streams.

### Federation, fix applier, agent context, migration and CI outputs

```python
from precono import (
    negotiate_schema, profile_trust, apply_fixes, to_agent_context, migrate,
    to_github_annotations, to_junit, to_checkstyle, to_codeclimate,
)

negotiate_schema(["0.2.0", "0.3.0"], ["0.3.0", "0.4.0"])       # "0.3"
profile_trust(profile, trusted_keys, revoked_keyids)           # "trusted" / ...
apply_fixes(sources, diagnostics, unsafe=False)               # {"sources", "applied", "skipped"}
to_agent_context(diagnostics, budget=None)                     # deterministic text
migrate(document)                                              # deep-copied 0.3.0 document
to_github_annotations(diagnostics)                             # workflow annotation lines
to_junit(diagnostics)                                          # JUnit XML
to_checkstyle(diagnostics)                                     # Checkstyle XML
to_codeclimate(diagnostics)                                    # Code Climate JSON + LF
```

`negotiate_schema` returns the highest common `<major>.<minor>` schema line.
`profile_trust` checks a profile signature against pinned digests and revoked
key ids (precedence `unsigned`, `revoked`, `unknown_key`, `digest_mismatch`,
`trusted`). `apply_fixes` applies safe edits (or `unsafe` when enabled; `manual`
is never applied) at Unicode scalar-value offsets, skipping overlapping or
out-of-range edits. `to_agent_context` renders deterministic blocks truncated
to a token budget (`ceil(chars / 4)`). `migrate` upgrades 0.1/0.2 documents to
0.3.0, including the legacy `Location` `document`/`element_id`/`line`/
`column`/`span` keys.

### Command-line interface

Installed as the `precono` console script (also `python -m precono`):

```sh
precono validate [--profile FILE]... [--registry FILE]... [--strict] FILE...
precono canonicalize FILE
precono collect --merge [--profile FILE]... [--registry FILE]... [--strict] [--output FILE] FILE...
precono fix [--unsafe] [--in-place] DIAGNOSTICS_FILE ARTIFACT_FILE...
precono migrate FILE
precono schema [NAME]
precono --version
```

Inputs are JSON or JSONL documents (bare messages, `Diagnostics` payloads or
stream envelopes). `collect --merge` takes all Diagnostic messages in input
order and writes one `Diagnostics` JSON payload. `precono fix` reads a
`Diagnostics` payload or a JSON array of diagnostics and one or more artifact
files (keyed by the path as given), prints the canonical JSON fix result, and
with `--in-place` rewrites changed artifacts. `precono migrate FILE` prints the
canonical JSON of the migrated document. Violation lines are written to
stdout as `FILE: /pointer [keyword]` (usage and parse errors go to stderr).
`precono schema` lists the schema target names; `precono schema NAME` prints
one embedded schema, enum or dictionary document (exit 2 on an unknown name).
`precono --version` prints the runtime version. Exit codes: `0` ok, `1`
validation/parse error, `2` usage/IO error.

## Tests

Build the PyO3 extension and run the suite (requires a Rust toolchain; the core `precono` crate is fetched from crates.io):

```sh
git submodule update --init
python3 -m pip install -e .
python3 -m pytest -q
```

## Packaging and distribution

```sh
python -m build   # builds dist/precono-<version>.tar.gz and a platform wheel (cp39-abi3)
```

The wheel bundles the compiled PyO3 `precono._native` extension (abi3,
Python 3.9+) and the JSON Schema contract from the `precono-schema/` submodule.
Validation, profile lint/registry checks, RFC 8785 canonical JSON and embedded
schema access run in the Rust core through `_native`, with the parsed embedded
Python data kept as the fallback when the extension is not built or
`PRECONO_SCHEMA_DIR` is set.

CI builds the sdist on Linux and platform wheels on Linux, macOS and Windows on
every change, verifies the native extension and schema files are present in
each wheel, runs the test suite against each installed wheel in a clean venv
(or target-platform container), and uploads distributions as `wheels-*`
artifacts. The wheel matrix covers Linux manylinux (x86_64, aarch64, ppc64le,
s390x), musllinux (x86_64, aarch64, armv7l, riscv64), macOS universal2, and
Windows (amd64, arm64, x86). The Release workflow
(`.github/workflows/release.yml`) rebuilds the sdist and all platform wheels,
publishes them to PyPI via
[Trusted Publishing](https://docs.pypi.org/trusted-publishers/) (OIDC, no
password or API token) from the `release` environment. Every GitHub release
attaches the sdist, platform wheels, a deterministic CycloneDX 1.5 `sbom.json`,
and `SHA256SUMS`; the publish step is idempotent so assets can be attached to an
already-published version.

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

## Schema 0.3

- `Diagnostic.fix` (applicability, confidence, rationale, edits, links) and
  classification labels on Diagnostic, Channel and LogEvent.
- `Diagnostics.provenance` and the `provenance` target.
- `StreamEnvelope` model, stream encode/decode helpers and environment
  discovery (`sink_from_env`, `correlation_id_from_env`).
- Policy grammar and evaluation (`parse_policy`, `evaluate_policy`,
  `apply_policy`).
- Content-addressed diagnostics (`content_key`, `Baseline`, multiplicity
  escalation), in-toto `attestation`, profile digest and registry discovery.
- SARIF 2.1.0, LSP and OTLP export adapters.
- Registry strict validation (`unknown_code`, `deprecated_code`) and the new
  validator `maximum` keyword.
- Federation helpers (`negotiate_schema`, `profile_trust`), machine-applicable
  fix applier (`apply_fixes`), agent context projection (`to_agent_context`),
  schema migration (`migrate`) and CI-native outputs (`to_github_annotations`,
  `to_junit`, `to_checkstyle`, `to_codeclimate`).
