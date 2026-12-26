# Fuego Labgrid Tests

Standalone open-source test suite for running tests migrated from
``fuego-core/tests`` with pytest and Labgrid against a Linux device under test
(DUT).

## Layout

- ``fuego/`` — migrated Fuego tests, helpers, manifests, data, and unit tests
- ``common/`` — shared Labgrid and pytest helpers
- ``docs/`` — Sphinx documentation
- ``scripts/install_labgrid.sh`` — local Labgrid virtual environment helper

## Setup

Install pytest and Labgrid in a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install pytest labgrid
```

Alternatively, ``scripts/install_labgrid.sh`` creates a Labgrid virtual
environment under ``~/labgrid-setup`` by default.

## Running tests

Run the framework unit tests from the repository root:

```bash
pytest -q fuego/tests/unit
```

Run the migrated tests against a DUT using a Labgrid environment file:

```bash
pytest --lg-env /path/to/labgrid-env.yaml fuego -q -rs
```

Tests that cross-compile require an SDK environment setup script:

```bash
export FUEGO_TOOLCHAIN_ENV=/path/to/environment-setup
```

See ``docs/source/fuego-framework.rst`` for the framework and test inventory,
and ``docs/source/device-security.rst`` for the device security checks.

## Documentation

Build the Sphinx documentation from the repository root:

```bash
make html
```

## License

Licensed under the Apache License, Version 2.0. See
[LICENSE](LICENSE) for the full license text.
