# Fuzzing

`fuzz_validate.py` is an [Atheris](https://github.com/google/atheris) libFuzzer
target covering every `precono.validate` schema target, profile lint,
strict registry validation, and RFC 8785 canonical JSON idempotence.

```sh
# Linux only: Atheris publishes manylinux wheels.
pip install --require-hashes -r requirements/fuzz.txt
pip install --no-deps -e .
python fuzz/fuzz_validate.py -max_total_time=60
```

CI runs a 15-second fuzz pass on every push and pull request.
