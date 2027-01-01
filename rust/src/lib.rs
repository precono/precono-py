//! PyO3 binding to the Rust Precono core.

use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use serde_json::{json, Value};

fn parse(input: &str) -> PyResult<Value> {
    serde_json::from_str(input).map_err(|error| PyValueError::new_err(format!("invalid JSON: {error}")))
}

fn serialise(value: &Value) -> PyResult<String> {
    serde_json::to_string(value).map_err(|error| PyValueError::new_err(error.to_string()))
}

#[pyfunction]
fn validate(target: &str, value_json: &str) -> PyResult<String> {
    let value = parse(value_json)?;
    serialise(&json!(precono::validate(target, &value)))
}

#[pyfunction]
fn validate_profile(value_json: &str) -> PyResult<String> {
    let value = parse(value_json)?;
    serialise(&json!(precono::validate_profile(&value)))
}

#[pyfunction]
#[pyo3(signature = (target, value_json, profiles_json, strict=false))]
fn validate_with_registry(
    target: &str,
    value_json: &str,
    profiles_json: &str,
    strict: bool,
) -> PyResult<String> {
    let value = parse(value_json)?;
    let profiles: Value = parse(profiles_json)?;
    let profiles = profiles
        .as_array()
        .ok_or_else(|| PyValueError::new_err("profiles must be a JSON array"))?;
    let errors = if strict {
        precono::validate_with_registry_strict(target, &value, profiles)
    } else {
        precono::validate_with_registry(target, &value, profiles)
    };
    serialise(&json!(errors))
}

#[pyfunction]
fn canonical_json(value_json: &str) -> PyResult<String> {
    let value = parse(value_json)?;
    Ok(precono::canonical_json(&value))
}

#[pyfunction]
fn schema_document(name: &str) -> PyResult<String> {
    let source = precono::embedded_schema_source(name)
        .ok_or_else(|| PyValueError::new_err(format!("unknown schema target: {name}")))?;
    let value = parse(source)?;
    serialise(&value)
}

#[pyfunction]
fn schema_targets() -> PyResult<Vec<&'static str>> {
    Ok(precono::EMBEDDED_SCHEMA_TARGETS.to_vec())
}

#[pyfunction]
fn enum_values(name: &str) -> Vec<String> {
    precono::schema()
        .enum_values(name)
        .into_iter()
        .map(str::to_owned)
        .collect()
}

#[pyfunction]
fn schema_version() -> &'static str {
    precono::SCHEMA_VERSION
}

#[pymodule]
fn _native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(validate, m)?)?;
    m.add_function(wrap_pyfunction!(validate_profile, m)?)?;
    m.add_function(wrap_pyfunction!(validate_with_registry, m)?)?;
    m.add_function(wrap_pyfunction!(canonical_json, m)?)?;
    m.add_function(wrap_pyfunction!(schema_document, m)?)?;
    m.add_function(wrap_pyfunction!(schema_targets, m)?)?;
    m.add_function(wrap_pyfunction!(enum_values, m)?)?;
    m.add_function(wrap_pyfunction!(schema_version, m)?)?;
    Ok(())
}
