====================
Repository structure
====================

The goal of this project is to provide a pytest and Labgrid framework for
running tests migrated from ``fuego-core/tests`` against a Linux device under
test (DUT).

``labgrid`` is used to automate interactions with the hardware, such as power
cycling, accessing the serial console, and executing commands on the DUT.
Tests are written using the ``pytest`` framework, which provides seamless
integration with the ``labgrid`` library.

::

    .
    ├── common/                 # Shared Labgrid and pytest helpers
    │   └── ...
    ├── fuego/                  # Migrated Fuego tests and test framework
    │   ├── benchmark/          # Migrated Benchmark tests
    │   ├── data/               # Migrated test scripts, data, and patches
    │   ├── functional/         # Migrated Functional tests
    │   ├── manifests/          # Pinned package metadata
    │   ├── security/           # Read-only device security checks
    │   └── tests/unit/         # Framework unit tests
    ├── docs/                   # Documentation
    ├── scripts/                # Helper scripts
    │   └── install_labgrid.sh  # Create venv and install Labgrid
    └── README.md
