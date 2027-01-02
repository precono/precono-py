from precono import SCHEMA_VERSION, VERSION


def test_runtime_version_shares_engine_major_minor():
    assert VERSION.split(".")[:2] == SCHEMA_VERSION.split(".")[:2]
