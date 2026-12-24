=========================
Fuego Migration Framework
=========================

The ``fuego/`` suite contains the shared framework used to migrate tests from
``fuego-core/tests`` to pytest and Labgrid.

Layout
------

::

    fuego/
    ├── conftest.py             # Labgrid and toolchain fixtures
    ├── manifests/packages.yaml # pinned latest-stable package metadata
    ├── helpers/
    │   ├── toolchain.py        # source SDK environment script
    │   ├── manifest.py         # manifest loading and validation
    │   ├── build.py            # fetch, patch, cross-build, stage
    │   ├── deploy.py           # copy files/directories to the DUT
    │   ├── run.py              # execute commands on the DUT
    │   ├── parser.py           # metric/log parsing
    │   └── criteria.py         # Fuego criteria evaluation
    ├── tools/
    │   └── inventory.py        # scan and classify fuego-core tests
    ├── functional/             # migrated Functional tests
    ├── data/                   # patches and migrated test data
    └── tests/unit/             # framework unit tests

Toolchain environment
---------------------

Cross-compilation takes the path to an SDK environment script:

.. code-block:: bash

    export FUEGO_TOOLCHAIN_ENV=/path/to/sdk/environment-setup
    export FUEGO_TOOLCHAIN_PROVIDER=buildroot   # or yocto (optional)
    export FUEGO_TARGET_ARCH=aarch64            # optional validation

The helper sources the script in a clean shell and captures the resulting
environment. It validates that a compiler is configured and, when
``FUEGO_TARGET_ARCH`` is set, that the cross compiler targets the expected
architecture.

Buildroot requires an SDK compiled with the host environment and providing an
``environment-setup`` script (for example built with ``make sdk`` and
relocated). Yocto SDKs provide ``environment-setup-*`` scripts. Raw toolchain
trees without a sourceable environment script are not supported.

Package manifest
----------------

``fuego/manifests/packages.yaml`` pins each package to the latest stable
upstream release:

.. code-block:: yaml

    packages:
      dhrystone:
        fuego_name: Benchmark.Dhrystone
        category: benchmark
        upstream: https://example.org/dhrystone
        version: 2.2.0
        url: https://example.org/dhrystone-2.2.0.tar.gz
        sha256: 0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef
        build_system: make
        patches:
          - path: fix.patch
            strip: 1
        expected_arch: aarch64
        tags: [benchmark, cpu]

Helpers
-------

- ``SourceCache.fetch()`` downloads and verifies pinned archives, using
  ``FUEGO_SRC_CACHE`` for caching.
- ``extract_archive()`` safely extracts tar/zip archives and can strip the
  single top-level source directory.
- ``apply_patch()`` applies patches with a configurable strip level.
- ``BuildContext`` prepares source and runs ``configure``, ``make``, or
  ``cmake`` inside the captured toolchain environment, then stages artifacts.
- ``Deployer`` transfers files/directories to the DUT using
  ``FileTransferProtocol`` when available or a base64 shell fallback.
- ``RemoteRunner`` executes commands and scripts on the DUT through a Labgrid
  ``CommandProtocol``.
- ``parser.py`` extracts metrics from logs with reusable regex rules.
- ``criteria.py`` evaluates Fuego reference, count, and case criteria.

Pytest fixtures
---------------

- ``fuego_command`` — DUT ``CommandProtocol`` (override driver with
  ``FUEGO_COMMAND_DRIVER``; optional ``FUEGO_COMMAND_PROTOCOL_NAME``).
- ``fuego_runner`` — ``RemoteRunner`` on top of ``fuego_command``.
- ``fuego_deployer`` — ``Deployer``; optional file transfer driver through
  ``FUEGO_FILE_TRANSFER_DRIVER``.
- ``fuego_toolchain`` — toolchain loaded from ``FUEGO_TOOLCHAIN_ENV``.
- ``fuego_manifest`` — loaded package manifest (override with
  ``FUEGO_MANIFEST``).
- ``fuego_source_cache`` — source archive cache.
- ``fuego_workdir`` — session build workspace.
- ``fuego_build_factory`` — factory for isolated ``BuildContext`` instances.

Inventorying fuego-core
-----------------------

The inventory tool scans a Fuego tests directory and reports categories,
source declarations, build systems, toolchain requirements, parsers,
criteria, patches, specs, and manifest migration status:

.. code-block:: bash

    source ~/labgrid-setup/.venv/bin/activate
    python -m fuego.tools.inventory ~/work/michael/fuego-core/tests \
        --manifest fuego/manifests/packages.yaml --format summary

Formats: ``summary``, ``yaml``, ``json``, or ``markdown``. Use ``--output`` to
write the report to a file.

Migrated tests
--------------

- ``Functional.bc`` — ``fuego/functional/test_bc.py``. Runs all Fuego specs
  (``default``, ``bc-add``, ``bc-mult``, ``bc-by2``), deploys the device script
  and verifies ``OK``/``FAIL`` output. Skips if ``bc`` is not installed on the
  DUT.

Running framework tests
-----------------------

From the repository root with the local Labgrid virtual environment:

.. code-block:: bash

    source ~/labgrid-setup/.venv/bin/activate
    pytest -q fuego/tests/unit
