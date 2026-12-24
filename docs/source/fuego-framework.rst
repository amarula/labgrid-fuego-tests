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
    │   ├── criteria.py         # Fuego criteria evaluation
    │   ├── recipes.py          # generic make/autotools/cmake/custom recipes
    │   └── results.py          # shared TEST-N status parsing/checks
    ├── tools/
    │   └── inventory.py        # scan, classify, and render migration backlog
    ├── benchmark/              # migrated Benchmark tests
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
relocated). Yocto SDKs provide ``environment-setup-*`` scripts. The migrated
tests derive target mappings from the SDK compiler's machine triple rather
than assuming aarch64, covering aarch64, arm/armv7, x86_64, i686, and
riscv32/riscv64 where the individual package supports them; architecture- or
hardware-specific requirements skip explicitly. Raw toolchain
trees without a sourceable environment script are not supported.

Package manifest
----------------

``fuego/manifests/packages.yaml`` pins each package to the latest stable
upstream release and lists build artifacts used by the generic recipes:

.. code-block:: yaml

    packages:
      dhrystone:
        fuego_name: Benchmark.Dhrystone
        category: benchmark
        upstream: https://example.org/dhrystone
        version: 2.2.0
        url: https://example.org/dhrystone-2.2.0.tar.gz
        sha256: 0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef
        source_type: archive     # archive, file, or git
        build_system: make       # make, autotools, cmake, custom, none
        artifacts: [demo]
        patches:
          - path: fix.patch
            strip: 1
        expected_arch: aarch64
        tags: [benchmark, cpu]

Helpers
-------

- ``SourceCache.fetch()`` downloads and verifies pinned archives or single
  source files, using ``FUEGO_SRC_CACHE`` for caching.
- ``SourceCache.fetch_git()`` clones a git repository at a pinned full commit
  (``source_type: git`` with required ``git_commit`` and optional
  ``git_ref``), checks that the requested ref resolves to that commit, and
  caches the verified checkout under ``FUEGO_SRC_CACHE/git``. Manifest entries
  using ``source_type: git`` specify ``url`` and ``git_commit`` instead of
  ``sha256``; ``git_ref`` documents the human-readable tag or branch used for
  the pin. Checkout symlinks that escape the source tree are rejected.
- ``BuildContext.prepare()`` extracts archives by default, copies a single
  pinned source file when the manifest sets ``source_type: file``, or copies
  a cached git checkout (including ``.git``) when it sets
  ``source_type: git``. The ``source_filename`` metadata field can rename the
  fetched file before patches are applied.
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
- ``recipes.py`` provides generic ``build_make``, ``build_autotools``,
  ``build_cmake``, and ``build_custom`` recipes plus ``stage_artifacts()``.
  Artifacts are read from the manifest ``artifacts`` metadata list unless
  passed explicitly.
- ``results.py`` provides shared ``TEST-N OK/FAIL`` parsing,
  ``check_status_results()``, expected-case validation, and property recording.
- ``target.py`` provides ``resolve_target_data_dir()`` for disk-backed test
  data. Set ``FUEGO_TARGET_DATA_DIR`` to an existing writable DUT directory to
  override discovery; otherwise writable non-pseudo filesystem mount points
  (preferring ``/data``, ``/mnt``, ``/media``) are tried before ``/var/tmp``
  and ``/tmp``. ``resolve_baseline_dir()`` returns the persistent
  ``fuego-baselines`` subdirectory under that data directory.
- ``baselines.py`` provides persistent DUT baseline helpers
  (``write_baseline()``, ``read_baseline()``, ``format_diff()``, and
  ``check_ok_output()``) used by the stateful snapshot tests.
- ``fuego_suite.py`` provides helpers for in-target Fuego command suites:
  ``check_suite_output()`` validates `` -> name: TEST-PASS/FAIL`` results,
  ``require_programs()`` skips when DUT programs are missing, and
  ``deploy_command_suite()`` stages the scripts and supporting assets.
- ``host_peer.py`` provides host-side peer helpers for network benchmarks:
  ``discover_host_ip()`` resolves the host address visible to the DUT
  (overridable with ``FUEGO_HOST_IP``), ``peer_server()`` manages a local
  server process with readiness checks and cleanup, and
  ``run_host_command()`` builds or runs host peer tools.

Pytest fixtures
---------------

- ``fuego_command`` — DUT ``CommandProtocol`` (override driver with
  ``FUEGO_COMMAND_DRIVER``; optional ``FUEGO_COMMAND_PROTOCOL_NAME``).
- ``fuego_runner`` — ``RemoteRunner`` on top of ``fuego_command``.
- ``fuego_deployer`` — ``Deployer``; optional file transfer driver through
  ``FUEGO_FILE_TRANSFER_DRIVER`` and, for named drivers,
  ``FUEGO_FILE_TRANSFER_DRIVER_NAME``.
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

Formats: ``summary``, ``yaml``, ``json``, ``markdown``, or ``backlog``. Use
``--output`` to write the report to a file. The ``backlog`` format lists tests
in migration order grouped by status.

Migration classification
~~~~~~~~~~~~~~~~~~~~~~~~

Every inventory entry receives a migration status, class, reasons, and
priority:

- ``migrated`` — already present in ``fuego/manifests/packages.yaml``.
- ``ready`` — can be migrated with the current framework. Classes are
  ``in-target``, ``simple-build``, ``patched-build``, ``complex-build``, and
  ``git-source`` (supported by manifest ``source_type: git``).
- ``needs-framework`` — blocked on a framework feature, currently
  ``shared-source`` for tests that source shared Fuego test utilities such as
  ``$FUEGO_CORE/tests/OpenSSL/openssl.sh``.
- ``deferred`` — requires special infrastructure or dependencies:
  ``fuego-meta``, ``hardware`` (including board-specific tests such as
  ``Benchmark.BF_power_test``, ``Functional.cmt``, and
  ``Functional.scifab``), ``network-peer``, ``large-suite``,
  ``external-deps``, or ``privileged``.
- ``blocked`` — malformed metadata, ``source-unavailable``, or ``incomplete``.
  Tests whose ``fuego_test.sh`` contains only the Fuego placeholder
  ``FIXTHIS: no test definition!`` (for example ``Functional.fsfuzz`` and
  ``Functional.mesa_demos``) are classified as ``blocked/incomplete`` until an
  upstream test definition exists.

Ready entries are ordered by priority: in-target, simple build, patched build,
complex build, then git source. The inventory JSON/YAML includes all
classification fields for automated batch selection.

Migration templates
-------------------

New tests should reuse the shared recipes and result helpers. A typical
manifest entry declares build artifacts:

.. code-block:: yaml

    packages:
      demo:
        fuego_name: Functional.demo
        version: "1.0"
        url: https://example.org/demo-1.0.tar.gz
        sha256: 0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef
        build_system: autotools
        artifacts: [demo, test-data.txt]

The test fixture builds and stages artifacts, while the run check uses the
shared status parser:

.. code-block:: python

    from fuego.helpers.recipes import build_autotools
    from fuego.helpers.results import (
        check_status_results,
        record_status_properties,
    )

    build = build_autotools(context, package)
    results, _criteria = check_status_results(
        result.output,
        load_criteria(),
        expected_cases=("test1", "test2"),
    )
    record_status_properties(record_property, results, prefix="demo")

Migrated tests
--------------

- ``Functional.bc`` — ``fuego/functional/test_bc.py``. Runs all Fuego specs
  (``default``, ``bc-add``, ``bc-mult``, ``bc-by2``), deploys the device script
  and verifies ``OK``/``FAIL`` output. Skips if ``bc`` is not installed on the
  DUT.
- ``Benchmark.Dhrystone`` — ``fuego/benchmark/test_dhrystone.py``. Uses the
  pinned upstream Dhrystone 2.2 source (``v2.2/dry.c``, commit
  ``66bb9df1a5dea67f33437b856bf68ae52bd5c90f``), cross-compiles the two-pass
  ``-DTIME``/``-DPASS2`` recipe with the SDK toolchain from
  ``FUEGO_TOOLCHAIN_ENV``, deploys the binary, and runs the Fuego specs
  (``default``, ``100M``, ``500M``, ``2000M``; the last two are marked
  ``slow``). It parses ``microseconds_for_one_run`` and ``Score`` and
  evaluates the migrated Fuego criteria (``Score > 0`` and ``min_pass: 1``).
  Dhrystone 2.2 automatically retries with more loops when the message
  ``Measured time too small to obtain meaningful results`` appears, so the
  test records that auto-scaling and validates the final metrics instead of
  treating the retry message as a failure. Skips when
  ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Functional.bzip2`` — ``fuego/functional/test_bzip2.py``. Uses the pinned
  upstream bzip2 1.0.8 source from sourceware, cross-compiles the ``bzip2``
  binary with the SDK toolchain, deploys it together with the upstream sample
  files and the migrated device test script, and runs the 11 Fuego
  compression/decompression and ``cmp`` test cases. It parses
  ``TEST-N OK/FAILED`` output and evaluates the migrated Fuego criteria
  (``default`` with ``min_pass: 11``). Skips when ``FUEGO_TOOLCHAIN_ENV`` is
  unset.
- ``Functional.zlib`` — ``fuego/functional/test_zlib.py``. Uses the pinned
  upstream zlib 1.4 source, cross-compiles the ``example`` and ``minigzip``
  binaries with the SDK toolchain, and runs the Fuego zlib checks on the DUT:
  a ``minigzip`` compress/decompress round-trip of ``hello world`` plus the
  zlib ``example`` self-test. It parses the result lines and reproduces the
  Fuego ``test_processing`` checks (one ``zlib test OK`` and no
  ``zlib test FAILED``). Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.Stream`` — ``fuego/benchmark/test_stream.py``. Uses the pinned
  upstream STREAM source (version 5.10, commit
  ``6703f7504a38a8da96b353cadafa64d3c2d7a2d3``), cross-compiles
  ``stream_c.exe`` with the SDK toolchain, runs the benchmark on the DUT,
  parses the Copy, Scale, Add and Triad rates, and evaluates the migrated
  Fuego reference thresholds (each rate ``>= 1`` MB/s). It also rejects
  STREAM validation failures. Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.Whetstone`` — ``fuego/benchmark/test_whetstone.py``. Uses the
  pinned upstream Netlib Whetstone 1.2 source (single-file
  ``source_type: file``), cross-compiles it with ``-DTIME`` and ``-lm`` using
  the SDK toolchain, runs the Fuego ``default`` spec (``LOOPS=100000``) on the
  DUT, parses the ``C Converted Double Precision Whetstones`` score, and
  evaluates the migrated Fuego criteria (``Score >= 1`` and
  ``min_pass: 1``). On fast CPUs where the 1-second timer reports
  ``Insufficient duration``, it retries with larger LOOPS values and records
  the auto-scaling. Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Functional.jpeg`` — ``fuego/functional/test_jpeg.py``. Uses the pinned
  upstream IJG JPEG 10 source, cross-compiles ``cjpeg``, ``djpeg`` and
  ``jpegtran`` with the SDK toolchain, and deploys them with the upstream test
  images and the migrated device test script. It runs the 12 Fuego
  encode/decode/transform and ``cmp`` test cases and evaluates the migrated
  Fuego criteria (``default`` with ``min_pass: 12``). Skips when
  ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.linpack`` — ``fuego/benchmark/test_linpack.py``. Uses the pinned
  upstream Netlib ``linpackc.new`` source, renames it to ``linpack.c``,
  applies the migrated Fuego patch to make it non-interactive, and
  cross-compiles it with ``-std=gnu89 -O -lm`` using the SDK toolchain. It
  runs the benchmark on the DUT, averages the KFLOPS rows as the Fuego parser
  does, and evaluates the migrated Fuego reference threshold
  (``linpack >= 1``). Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Functional.tar`` — ``fuego/functional/test_tar.py``. Migrates the Fuego
  tar command test scripts and data files, deploys them to the DUT, runs the
  10 create/extract/list/help cases, and validates the parsed status results.
  Skips if ``tar`` is not installed on the DUT.
- ``Functional.year2038`` — ``fuego/functional/test_year2038.py``. Deploys and
  runs the Fuego perl time-conversion script on the DUT and reproduces the
  ``test_processing`` check limiting ``1901`` occurrences to at most one.
  Skips if ``perl`` is not installed on the DUT.
- ``Functional.hello_world`` — ``fuego/functional/test_hello_world.py``. Uses
  the pinned Fuego hello-test 1.1 archive, builds ``hello`` through the shared
  ``build_make`` recipe, deploys it, and runs all Fuego specs
  (``default``, ``hello-fail``, ``hello-random``) with the corresponding
  result expectations. Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.himeno`` — ``fuego/benchmark/test_himeno.py``. Uses the pinned
  Fuego himeno 2.0 source archive, builds ``bmt`` with the shared
  ``build_custom`` recipe and SDK toolchain, runs the benchmark on the DUT,
  parses ``MFLOPS measured``, and evaluates the migrated Fuego reference
  threshold (``himeno >= 1``). Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Functional.croco`` — ``fuego/functional/test_croco.py``. Uses the pinned
  upstream libcroco 0.6.13 source, builds it with the shared
  ``build_autotools`` recipe, stages ``csslint-0.6``, the ``test0``-``test6``
  binaries, libcroco shared library, and upstream CSS inputs, and runs the 10
  Fuego parser/csslint cases. It evaluates the migrated Fuego criteria
  (``default`` with ``min_pass: 10``). The SDK sysroot must provide glib-2.0
  and libxml-2.0 development files. Skips when ``FUEGO_TOOLCHAIN_ENV`` is
  unset.
- ``Functional.libspeex`` — ``fuego/functional/test_speex.py``. Uses the pinned
  upstream Speex 1.2.1 source, builds static ``speexenc`` and ``speexdec``
  binaries with the shared ``build_autotools`` recipe, stages available
  ``libogg`` and ``libspeexdsp`` runtime libraries from the SDK sysroot, and
  deploys them with the migrated ``1.wav`` test input. It runs the Fuego
  encode/decode cases and evaluates the migrated Fuego criteria (``default``
  with ``min_pass: 2``). Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Functional.libogg`` — ``fuego/functional/test_libogg.py``. Fuego's
  ``libogg`` test uses the same Speex source and encode/decode actions as
  ``Functional.libspeex``; migrates the duplicate test with its own manifest
  entry, data, and criteria checks.
- ``Functional.libtar`` — ``fuego/functional/test_libtar.py``. Uses the pinned
  libtar 1.2.20 source, runs ``autoreconf``, configures with ``-std=gnu89``
  via the shared ``build_autotools`` recipe, and deploys ``libtar`` and
  ``libtar.so.0``. It runs the Fuego archive create/list/extract cases and
  evaluates the migrated Fuego criteria (``default`` with ``min_pass: 3``).
  Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.ebizzy`` — ``fuego/benchmark/test_ebizzy.py``. Uses the pinned
  Fuego ebizzy 0.3 source, builds ``ebizzy`` with the shared ``build_custom``
  recipe, runs the Fuego default spec on the DUT, parses the records/s
  result, and evaluates the migrated Fuego reference threshold
  (``ebizzy >= 1``). Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Functional.stress`` — ``fuego/functional/test_stress.py``. Uses the pinned
  Fuego stress 1.0.4 source, builds ``src/stress`` with the shared
  ``build_autotools`` recipe, runs the Fuego default stress workload on the
  DUT, and checks the ``successful run completed in`` processing marker.
  Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Functional.nss`` — ``fuego/functional/test_nss.py``. Runs the Fuego
  ``shlibsign --help`` usage check on the DUT and validates the migrated
  ``nss`` test-case status. Skips if ``shlibsign`` is not installed on the
  DUT.
- ``Functional.linus_stress`` — ``fuego/functional/test_linus_stress.py``.
  Builds the pinned Fuego linus_stress source with the shared ``build_make``
  recipe, sets and restores the dirty-ratio sysctls on the DUT as the Fuego
  script does, runs the mmap stress test, and rejects reported chunk
  corruption. Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.tiobench`` — ``fuego/benchmark/test_tiobench.py``. Uses the
  pinned Fuego tiobench 0.3.3 source, applies the Fuego conflicting-types
  patch, builds ``tiotest`` with the shared ``build_custom`` recipe and
  ``-std=gnu89``, runs the ``-S`` and ``-W`` workloads in a temporary DUT
  directory, parses the eight rates, and evaluates the migrated Fuego
  reference thresholds. Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Functional.brctl`` — ``fuego/functional/test_brctl.py``. Deploys the Fuego
  brctl test scripts, runs the 6 bridge add/delete/show/set cases, and
  validates the parsed status results. Skips if ``brctl`` is not installed on
  the DUT.
- ``Functional.ipv6connect`` — ``fuego/functional/test_ipv6connect.py``. Uses
  the pinned Fuego ipv6connect source, builds it with the shared
  ``build_make`` recipe, deploys it, and runs the loopback IPv4/IPv6
  connect/accept test on the DUT. Skips when ``FUEGO_TOOLCHAIN_ENV`` is
  unset.
- ``Benchmark.nbench_byte`` — ``fuego/benchmark/test_nbench_byte.py``. Uses
  the pinned Fuego nbench 2.2.3 source, applies the Fuego Makefile patch to
  disable host pointer probing, builds ``nbench`` with the shared
  ``build_custom`` recipe, and runs the benchmark on the DUT. It parses the
  nbench indexes and per-test new-index scores and evaluates the migrated
  Fuego reference thresholds. Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.hackbench`` — ``fuego/benchmark/test_hackbench.py``. Uses the
  pinned upstream rt-tests 2.11 source, builds the ``hackbench`` binary with
  the shared ``build_custom`` recipe and explicit ``CC``/``CFLAGS`` make
  overrides, and runs the Fuego ``default``, ``pipes``, ``threads`` and
  ``stress`` specs (``stress`` is marked ``slow``). It parses the elapsed
  ``Time`` value and evaluates the migrated Fuego criteria (``Time <= 100``
  and ``min_pass: 1``). Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.signaltest`` — ``fuego/benchmark/test_signaltest.py``. Uses
  the pinned upstream rt-tests 2.11 source, builds ``signaltest`` through the
  shared rt-tests helper, and runs the Fuego ``default`` spec on the DUT. It
  aggregates the per-thread minimum, average and maximum latencies and
  evaluates the migrated Fuego reference thresholds (each ``<= 1000``).
  Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.cyclictest`` — ``fuego/benchmark/test_cyclictest.py``. Uses
  the pinned upstream rt-tests 2.11 source, builds ``cyclictest`` through the
  shared rt-tests helper, and runs the Fuego ``default`` 20-second SMP spec on
  the DUT. It aggregates the per-thread latencies and evaluates the migrated
  Fuego reference thresholds (each ``<= 1000``). Skips when
  ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.sigwaittest`` — ``fuego/benchmark/test_sigwaittest.py``. Uses
  the pinned upstream rt-tests 2.11 source, builds ``sigwaittest`` through the
  shared rt-tests helper, and runs the Fuego ``default`` spec with ``-q`` so
  only the final receiver summary is captured. It aggregates the latencies
  and evaluates the migrated Fuego reference thresholds (each ``<= 100``).
  Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.ptsematest`` — ``fuego/benchmark/test_ptsematest.py``. Uses
  the pinned upstream rt-tests 2.11 source, builds ``ptsematest`` through the
  shared rt-tests helper, and runs the Fuego ``default`` 100000-loop spec with
  ``-q`` so only the final receiver summary is captured. It aggregates the
  latencies and evaluates the migrated Fuego reference thresholds (each
  ``<= 100``). Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.svsematest`` — ``fuego/benchmark/test_svsematest.py``. Uses
  the pinned upstream rt-tests 2.11 source, builds ``svsematest`` through the
  shared rt-tests helper, and runs the Fuego ``default`` spec with ``-q`` so
  only the final receiver summary is captured. It aggregates the latencies
  and evaluates the migrated Fuego reference thresholds (each ``<= 100``).
  Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.pmqtest`` — ``fuego/benchmark/test_pmqtest.py``. Uses the
  pinned upstream rt-tests 2.11 source, builds ``pmqtest`` through the shared
  rt-tests helper, and runs the Fuego ``default`` spec with ``-q`` so only the
  final receiver summary is captured. It aggregates the latencies and
  evaluates the migrated Fuego reference thresholds (each ``<= 100``). Skips
  when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.migratetest`` — ``fuego/benchmark/test_migratetest.py``. Uses
  the pinned upstream rt-tests 2.11 source, builds ``rt-migrate-test`` through
  the shared rt-tests helper, and runs the Fuego ``default`` ``-l 10`` spec on
  the DUT. It aggregates the per-task interval metrics and evaluates the
  migrated Fuego reference thresholds (each ``<= 30000``). Skips when
  ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.deadlinetest`` — ``fuego/benchmark/test_deadlinetest.py``. Uses
  the pinned upstream rt-tests 2.11 source, builds ``deadline_test`` through
  the shared rt-tests helper, and runs the Fuego ``default`` ``-t 4`` spec on
  the DUT. It aggregates the per-thread interval metrics and evaluates the
  migrated Fuego reference thresholds (each ``<= 50000``). Skips when
  ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.dd`` — ``fuego/benchmark/test_dd.py``. Detects the root
  filesystem block device on the DUT, runs the Fuego 1 GB ``dd`` read with
  ``time``, parses the elapsed ``real`` time, and evaluates the migrated Fuego
  reference threshold (``< 60`` seconds). Skips if ``dd`` is not installed on
  the DUT.
- ``Functional.fixesproto`` — ``fuego/functional/test_fixesproto.py``.
  Deploys the Fuego fixesproto check script, verifies the XFixes headers and
  ``fixesproto.pc`` pkg-config file on the DUT, and validates the three
  ``TEST-N OK/FAIL`` status results.
- ``Functional.xorg-macros`` — ``fuego/functional/test_xorg_macros.py``.
  Deploys the Fuego xorg-macros check script, verifies the X.Org autoconf
  macros and pkg-config file on the DUT, and validates the two
  ``TEST-N OK/FAIL`` status results.
- ``Functional.pam`` — ``fuego/functional/test_pam.py``. Deploys the Fuego
  PAM test scripts, runs ``pam_timestamp_check -k`` on the DUT, and validates
  the parsed status result. Skips if ``pam_timestamp_check`` is not installed
  on the DUT.
- ``Functional.synctest`` — ``fuego/functional/test_synctest.py``. Uses the
  pinned Fuego synctest source, builds ``synctest`` with the shared
  ``build_make`` recipe, deploys it, and runs the Fuego ``default`` spec in a
  configurable disk-backed DUT directory (see ``resolve_target_data_dir()``).
  It validates the migrated ``PASS : sync interrupted`` processing marker.
  Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Functional.rmaptest`` — ``fuego/functional/test_rmaptest.py``. Uses the
  pinned Fuego rmaptest source, builds ``rmap-test`` with the shared
  ``build_make`` recipe, deploys it, and runs the Fuego ``default`` 100-task,
  100-VMA workload in a temporary DUT directory. Skips when
  ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Functional.crashme`` — ``fuego/functional/test_crashme.py``. Uses the
  pinned Fuego crashme 2.4 source, applies the migrated 2.4-9 portability
  patch, builds ``crashme`` with the shared ``build_make`` recipe, deploys
  it, and runs the Fuego ``default`` workload. It validates the ``0 ...  3000``
  exit-status summary marker. Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Functional.bsdiff`` — ``fuego/functional/test_bsdiff.py``. Uses the pinned
  upstream bsdiff 4.3 source, builds ``bsdiff`` and ``bspatch`` with the SDK
  toolchain and libbz2, deploys them with the migrated Fuego data files, and
  runs the create/patch/compare cases. It validates the three
  ``TEST-N OK/FAIL`` status results. Skips when ``FUEGO_TOOLCHAIN_ENV`` is
  unset.
- ``Functional.aiostress`` — ``fuego/functional/test_aiostress.py``. Uses the
  pinned Fuego aiostress 0.21 source, builds ``aiostress`` with the shared
  ``build_custom`` recipe and SDK libaio, stages the SDK ``libaio.so.1``
  runtime library, and runs the Fuego ``default`` 20M workload in a temporary
  DUT directory. Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.fs_mark`` — ``fuego/benchmark/test_fs_mark.py``. Uses the
  pinned Fuego fs_mark 3.2 source, applies the migrated no-static link patch,
  builds ``fs_mark`` with the shared ``build_make`` recipe, and runs the Fuego
  ``default`` 1000-file, 1 MB workload in a temporary DUT directory. It parses
  the final fs_mark statistics row and evaluates the migrated Fuego
  ``FS_Mark > 15`` files/sec criterion. Skips when ``FUEGO_TOOLCHAIN_ENV`` is
  unset.
- ``Benchmark.ffsb`` — ``fuego/benchmark/test_ffsb.py``. Uses the pinned
  Fuego ffsb 6.0-rc2 source, refreshes the autotools config scripts, builds
  ``ffsb`` with the shared ``build_autotools`` recipe, and runs the migrated
  ``profile_everything`` workload in a configurable disk-backed DUT directory
  (see ``resolve_target_data_dir()``). It parses the operation, throughput and
  syscall latency metrics and evaluates the migrated Fuego criteria document.
  Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Functional.pixman`` — ``fuego/functional/test_pixman.py``. Uses the
  pinned upstream pixman 0.46.4 source, generates a Meson cross file from the
  SDK toolchain, builds the 30 Fuego test binaries statically, deploys them
  with the migrated test script, and validates all ``TEST-N OK/FAILED``
  results. Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Functional.ethtool`` — ``fuego/functional/test_ethtool.py``. Deploys the
  Fuego ethtool test scripts and board helper library, runs the ``help``,
  ``show`` and ``driver`` checks on the DUT, and validates the parsed status
  results. Skips if ``ethtool`` is not installed on the DUT.
- ``Functional.file`` — ``fuego/functional/test_file.py``. Deploys the Fuego
  ``file`` command test scripts, runs the help and bash-script detection
  checks on the DUT, and validates the parsed status results. Skips if
  ``file`` is not installed on the DUT.
- ``Functional.ltrace`` — ``fuego/functional/test_ltrace.py``. Deploys the
  Fuego ltrace test scripts, runs the count, help, output, syscall and time
  checks on the DUT, and validates the parsed status results. Skips if
  ``ltrace`` is not installed on the DUT.
- ``Functional.logrotate`` — ``fuego/functional/test_logrotate.py``. Deploys
  the Fuego logrotate test scripts and data files, runs the config, help,
  rotation, size and status checks on the DUT, and validates the parsed
  status results. Skips if ``logrotate`` or ``date`` is not installed on the
  DUT.
- ``Functional.curl`` — ``fuego/functional/test_curl.py``. Runs the Fuego
  curl command tests (downloads, range request, verbose, version, speed-limit
  and quiet options) on the DUT and validates the six status results. Skips
  if ``curl`` is not installed on the DUT.
- ``Benchmark.fio`` — ``fuego/benchmark/test_fio.py``. Uses the pinned
  upstream fio 3.43 source, cross-compiles ``fio`` with the SDK toolchain,
  stages the SDK ``libaio.so.1`` runtime library, and runs the migrated
  ``ssd-test.fio`` and ``fsx.fio`` profiles in a configurable disk-backed DUT
  directory. It parses the six bandwidth metrics and evaluates the migrated
  Fuego criteria. Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.bonnie`` — ``fuego/benchmark/test_bonnie.py``. Uses the pinned
  upstream bonnie++ 2.00a source, applies the migrated configure
  cross-compile patch, builds ``bonnie++`` with the shared
  ``build_autotools`` recipe, and runs the migrated ``default`` 32 MiB
  workload in a configurable disk-backed DUT directory. It parses the latest
  bonnie++ CSV result line and evaluates the migrated Fuego criteria. Skips
  when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Functional.libpcap`` — ``fuego/functional/test_libpcap.py``. Uses the
  pinned upstream libpcap 1.11.1 source, builds a static library and the Fuego
  test programs with the shared ``build_autotools`` recipe, and deploys them
  with an adapted test script that handles the latest testprog options
  (``capturetest``/``selpolltest`` run until signalled). It validates the
  seven ``TEST-N OK/FAILED`` results. Skips when ``FUEGO_TOOLCHAIN_ENV`` is
  unset.
- ``Functional.busybox`` — ``fuego/functional/test_busybox.py``. Deploys the
  Fuego busybox test scripts and data assets, generates the Fuego skiplist
  from DUT capabilities (``expect``, ``tr``, root, python3, syslog), serves
  the wget fixture locally, and validates the busybox command test statuses.
  Skips if ``busybox`` is not installed on the DUT.
- ``Functional.filesystem_compare`` —
  ``fuego/functional/test_filesystem_compare.py``. Migrates the
  ``save_baseline`` and ``default`` modes on the DUT. It stores the
  ``ls -l /bin`` baseline persistently under ``fuego-baselines`` in the
  configurable DUT data directory, fails when the baseline is missing, and
  compares subsequent snapshots against it.
- ``Functional.check_mounts`` — ``fuego/functional/test_check_mounts.py``.
  Migrates the default and ``save_baseline`` modes on the DUT. Snapshots
  from ``mount`` are stored persistently under ``fuego-baselines`` in the
  configurable DUT data directory via ``resolve_baseline_dir()``; the first
  default run saves a warning-marked baseline and fails as in Fuego, and the
  ``save_baseline`` mode writes a clean baseline for subsequent comparisons.
- ``Functional.module_init_tools`` —
  ``fuego/functional/test_module_init_tools.py``. Deploys the Fuego
  module-init-tools scripts and board helper, migrates the ``default``
  (``uvesafb``) and ``ufs`` specs, and validates the ``depmod``, ``insmod``,
  ``lsmod``, ``modinfo``, ``modprobe``, and ``rmmod`` results. Skips when the
  module tools are missing or the selected module is not available on the DUT.
- ``Functional.atmtcp`` — ``fuego/functional/test_atmtcp.py``. Deploys the
  Fuego atmtcp script and tests, runs the help and virtual cases, cleans up
  the daemon and module load state, and validates the parsed results. Skips
  if ``atmtcp``, ``lsmod``, or ``modprobe`` is missing or the ``atmtcp``
  kernel module is unavailable.
- ``Functional.trousers`` — ``fuego/functional/test_trousers.py``. Deploys
  the Fuego trousers script, tests, and board helper, runs the help and start
  cases, and validates the parsed results. Skips if ``tcsd`` is missing on
  the DUT.
- ``Functional.ospf6d`` — ``fuego/functional/test_ospf6d.py``. Deploys the
  Fuego ospf6d script, tests, data, and board helper, applies the configurable
  interface ``FUEGO_OSPF6D_IFETH`` (default ``eth0``) to the zebra config,
  runs the logfile, pidfile, ps, and syslog cases, and validates the parsed
  results. Skips if ``ospf6d`` or ``zebra`` is missing on the DUT.
- ``Functional.ospfd`` — ``fuego/functional/test_ospfd.py``. Deploys the Fuego
  ospfd script, tests, data, and board helper, applies the configurable
  interface ``FUEGO_OSPFD_IFETH`` (default ``eth0``) to the zebra config,
  runs the logfile, pidfile, ps, and syslog cases, and validates the parsed
  results. Skips if ``ospfd`` or ``zebra`` is missing on the DUT.
- ``Functional.openvpn`` — ``fuego/functional/test_openvpn.py``. Deploys
  the Fuego openvpn script, tests, data, and board helper, applies the client
  server address from ``FUEGO_OPENVPN_SRV_IP`` (default ``127.0.0.1``), runs
  the genkey and client/server cases, and validates the 11 parsed results.
  Skips if ``openvpn``, ``netstat``, or ``ifconfig`` is missing, or when
  ``/dev/net/tun`` is unavailable; ``openvpn`` is absent on Voyager.
- ``Functional.openhpid`` — ``fuego/functional/test_openhpid.py``. Deploys
  the Fuego openhpid script, test, and board helper, runs the ps case, and
  validates the parsed result. Skips if ``openhpid`` is missing on the DUT.
- ``Functional.openct`` — ``fuego/functional/test_openct.py``. Deploys the
  Fuego openct script, tests, and board helper, runs the help and status
  cases, and validates the parsed results. Skips if ``openct-control`` or
  ``openct-tool`` is missing on the DUT.
- ``Functional.nfs`` — ``fuego/functional/test_nfs.py``. Deploys the Fuego
  NFS script, tests, and board helper, runs the nfsstat, nfsiostat, and
  server daemon process cases, and validates the parsed results. Skips if
  ``nfsstat``, ``nfsiostat``, ``rpc.nfsd``, ``rpc.statd``, or ``rpc.mountd``
  is missing on the DUT.
- ``Functional.net-snmp`` — ``fuego/functional/test_net_snmp.py``. Deploys
  the Fuego net-snmp script, tests, data, and board helper, runs the 13
  ``snmpd``/``snmptrapd`` cases, and validates the parsed results. The target
  address for the SNMP checks can be overridden with
  ``FUEGO_NET_SNMP_IPADDR``. Skips if the net-snmp client programs are
  missing on the DUT.
- ``Functional.dovecot`` — ``fuego/functional/test_dovecot.py``. Deploys the
  Fuego dovecot script, tests, and board helper, runs the listen, logfile,
  pidfile, and ps cases, and validates the parsed results. Skips if
  ``dovecot`` is not installed on the DUT.
- ``Functional.cryptsetup`` — ``fuego/functional/test_cryptsetup.py``.
  Deploys the Fuego cryptsetup script and tests, runs the help and create
  cases, and validates the parsed results. Skips if ``cryptsetup`` or
  ``expect`` is missing on the DUT; both are absent on Voyager.
- ``Functional.bgpd`` — ``fuego/functional/test_bgpd.py``. Deploys the Fuego
  bgpd script, tests, data, and board helper, applies configurable interface
  and router values (``FUEGO_BGPD_IFETH``, ``FUEGO_BGPD_ROUTER``, and
  ``FUEGO_BGPD_ROUTER_ID``), runs the logfile, pidfile, ps, and syslog cases,
  and validates the parsed results. Skips if ``bgpd`` or ``zebra`` is missing.
- ``Functional.at`` — ``fuego/functional/test_at.py``. Deploys the Fuego at
  daemon script, tests, data, and board helper, runs the ten allow/deny,
  atq, atrm, job, pidfile, ps, and syslog cases, and validates the parsed
  results. Skips if ``at``, ``atq``, ``atrm``, ``useradd``, or ``userdel``
  is not installed on the DUT.
- ``Functional.acpid`` — ``fuego/functional/test_acpid.py``. Deploys the
  Fuego acpid script, tests, data, and board helper, runs the help, logfile,
  ps, reload, and socketfile cases, and validates the parsed results. Skips if
  ``acpid`` is not installed on the DUT.
- ``Functional.expat`` — ``fuego/functional/test_expat.py``. Pins the Fuego
  Expat 2.0.0 source and XML conformance suite because the migrated Fuego
  criteria (at least 1768 ``.xml passed.`` and at most 41 ``.xml failed.``)
  depend on that release and the 2008 suite. Applies the three migrated
  patches, cross-compiles static Expat, ``xmlwf``, and ``runtestspp``,
  deploys the XML suite, and validates the combined test output. Skips when
  ``FUEGO_TOOLCHAIN_ENV`` is unset or the target lacks the required shell and
  archive tools.
- ``Functional.fuse`` — ``fuego/functional/test_fuse.py``. Uses upstream
  libfuse 2.9.9, the last 2.x release with the Fuego example filesystems
  (``hello``, ``fioc``, ``fsel``), applies the three Fuego build patches plus
  a closefrom portability patch for newer glibc, and cross-compiles the
  library, examples, and ``fusermount``. It deploys the
  built library in a writable temporary directory with ``LD_LIBRARY_PATH``
  rather than installing into ``/usr/lib``, runs the seven TAP cases, cleans
  up any remaining mounts, and skips if ``/dev/fuse`` or the archive/mount
  tools are unavailable. Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Functional.imagemagick`` — ``fuego/functional/test_imagemagick.py``.
  Deploys the migrated ImageMagick images, MSL incantation, and 21-command
  script, then validates the parsed results. Skips if any of the eight
  ImageMagick programs is missing; they are absent on Voyager.
- ``Functional.pi_tests`` — ``fuego/functional/test_pi_tests.py``. Uses the
  shared latest stable rt-tests 2.11 source and build helper to cross-compile
  ``pi_stress``, deploys it, temporarily adjusts RT bandwidth when required,
  runs the default ``--duration=60`` priority-inversion workload as root on
  the DUT, and validates the migrated Fuego criteria: no ``ERROR:`` lines, no
  deadlock report, and a ``Total inversion performed`` summary. Skips when
  ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.lmbench2`` — ``fuego/benchmark/test_lmbench2.py``. Uses the
  pinned Fuego lmbench3 source and eight patches, including the migrated
  automatic ``config-run`` prompts, memory cap, shortened benchmark tries, a
  libtirpc portability patch for the modern SDK, and a ``getsummary`` anchor
  fix to avoid matching mount-option ``size=16...`` lines instead of
  ``lat_ctx`` output. It stages the scripts, binaries, and ``libtirpc.so.3``
  runtime, runs ``config-run``, ``results``, and ``getsummary`` in a temporary
  DUT data directory, parses the 47 lmbench metrics from the summary tables,
  and evaluates the migrated reference thresholds. Skips when
  ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.OpenSSL`` — ``fuego/benchmark/test_openssl.py``. Uses the
  pinned OpenSSL 4.1.1 source and the shared ``fuego/helpers/openssl.py``
  cross-build helper with the modern configure flow, host Perl, and stripped
  runtime libraries. It stages ``openssl`` and the shared libraries, runs
  ``openssl speed md5 aes-192-cbc sha512`` on the DUT, parses the five Fuego
  sizes for those algorithms, and evaluates the migrated 15 reference
  thresholds. Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Functional.OpenSSL`` — ``fuego/functional/test_openssl.py``. Reuses the
  shared OpenSSL 4.1.1 build helper with test binaries enabled, stages the
  selected modern test programs, EVP SHA data, shared libraries, and legacy
  provider, and runs them on the DUT. It preserves the migrated Fuego
  criterion requiring at least 169 ``passed|ok`` markers while additionally
  checking command exit status and TAP ``not ok`` failures. Programs retired
  from the old OpenSSL 1.0.0 suite are documented in the test module; modern
  ``sha_test``, ``mdc2test``, ``rand_status_test``, and ``evp_test``
  replacements are included. Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.aim7`` — ``fuego/benchmark/test_aim7.py``. Uses the pinned
  Fuego AIM7 7.0.1.13 source, applies the migrated NSIG printf patch, builds
  ``reaim`` with ``-fcommon`` and libaio, stages the SDK ``libaio.so.1``
  runtime library, and runs the ``workfile.short`` and
  ``workfile.all_utime`` workloads in a temporary directory under the
  configurable DUT data directory. It parses both ``Max Jobs per Minute``
  results and evaluates the migrated ``short`` and ``utime`` reference
  thresholds. Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.dbench3`` — ``fuego/benchmark/test_dbench3.py``. Applies the
  migrated startup-semaphore patch, cross-compiles dbench, and runs the
  migrated specs. The ``default`` and ``testdir`` specs use a temporary
  directory under the configurable DUT data directory; ``sata``, ``mmc``, and
  ``usb`` require ``FUEGO_DBENCH3_<DEV>_DEV``/``_MP`` environment values and
  skip otherwise. It parses the throughput metric and skips when
  ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.sysbench`` — ``fuego/benchmark/test_sysbench.py``. Pins the
  Fuego sysbench 0.4.8 source and its two cross-compile patches, regenerates
  ``configure`` with ``autogen.sh``, cross-compiles ``sysbench`` with input
  output disabled, runs the migrated four-thread CPU prime calculation with
  validation, and parses the total time and thread fairness metrics. Skips
  when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.Java`` — ``fuego/benchmark/test_java.py``. Fetches the pinned
  Fuego ``java_perf.tar`` SciMark2 and DaCapo 9.12-bach jars from the source
  cache, deploys them, runs the six Java benchmark commands, parses the
  SciMark and DaCapo metrics, and evaluates the migrated ``reference.log``
  thresholds. Skips before fetching when ``java`` is missing on the DUT.
- ``Functional.protobuf`` — ``fuego/functional/test_protobuf.py``. Deploys
  the migrated protobuf example schema and ``protoc`` code-generation script,
  runs the C++, Java, and Python generation checks, and validates the four
  results. Skips if ``protoc`` is not installed on the DUT.
- ``Functional.initscripts`` — ``fuego/functional/test_initscripts.py``.
  Deploys the Fuego initscripts scripts, runs the ``halt``, ``ifdown_ifup``,
  and ``sendsigs`` checks, and preserves Fuego ``PASS``/``SKIP``/``FAIL``
  results. Loopback is restored in ``finally``. On Voyager
  ``/etc/init.d/halt`` and ``/etc/init.d/sendsigs`` are missing and
  ``ifdown lo`` needs ``/etc/network/interfaces``, so all three cases fail;
  skips if ``ifup``, ``ifdown``, or ``ifconfig`` is missing.
- ``Functional.perl-xml-simple`` —
  ``fuego/functional/test_perl_xml_simple.py``. Deploys the Fuego Perl
  XML::Simple script, test, and data, and validates the single
  ``xml-simple-test01`` result. On Voyager ``perl`` is installed but
  ``XML::Simple`` is missing, so the case reports ``TEST-FAIL`` as in Fuego.
- ``Functional.net-tools`` — ``fuego/functional/test_net_tools.py``. Runs the
  Fuego net-tools command checks (``arp``, ``hostname``, ``ifconfig``,
  ``ipmaddr``, ``iptunnel``, ``netstat``, and ``route``) and validates the
  seven results. On Voyager ``arp``, ``ipmaddr``, and ``iptunnel`` are
  missing, so those three cases fail while the other four pass.
- ``Functional.iputils`` — ``fuego/functional/test_iputils.py``. Runs the six
  Fuego IPv6 route, ``traceroute6``, ``clockdiff``, ``ping``, and
  ``tracepath`` checks and validates the parsed results. The test requires
  all iputils programs and external hostnames, so it skips before mutating
  the DUT route when any required program is missing.
- ``Functional.iptables`` — ``fuego/functional/test_iptables.py``. Runs the
  nine Fuego iptables filter, mangle, raw, chain, and save checks on the DUT,
  validating the parsed results. Rules are saved before the run and restored
  in ``finally``; skips if ``iptables``, ``iptables-save``, or
  ``iptables-restore`` is missing or the existing rules cannot be saved. On
  Voyager the mangle ``TOS`` and ``raw`` table cases fail because the target
  kernel lacks those tables; the other seven cases pass and the original
  rules are restored.
- ``Functional.kmod`` — ``fuego/functional/test_kmod.py``. Runs the Fuego
  ``insmod``, ``lsmod``, ``modinfo``, ``rmmod``, ``depmod``, ``modprobe``, and
  ``kmod list`` checks against the ``rfcomm`` module, validates nine status
  results, and restores the previous module load state. Skips if the kmod
  programs are missing, ``rfcomm`` is not a loadable module file (for example
  when built in), or the kernel modules directory is read-only.
- ``Functional.iperf3_server`` — ``fuego/functional/test_iperf3_server.py``.
  Deploys the Fuego localhost iperf3 server/client script suite, runs its
  eight help, version, TCP, UDP, and port cases on the DUT, and validates the
  parsed status results. The migrated client scripts wait briefly after
  starting the iperf3 daemon to avoid the upstream startup race with iperf3
  3.18. Skips if ``iperf3``, ``netstat``, or ``killall`` is not installed on
  the DUT.
- ``Functional.linaro`` — ``fuego/functional/test_linaro.py``. Fetches the
  pinned Linaro test-definitions git checkout (tag ``2026.09.02``) through
  the git source support, stages the checkout and pure-Python runner
  dependencies on the DUT through Labgrid, and runs the upstream
  ``test-runner`` in local mode as root. It parses the generated
  ``result.json`` statuses and validates the default smoke test definition
  and the ``smoke`` spec (``TESTS=pwd``). The default smoke definition checks
  ``lsb_release``; on targets where it is not installed and upstream package
  installation skips the unsupported distribution, that case reports
  ``lsb_release=FAIL`` as in Fuego. Skips when host ``pexpect``,
  ``ptyprocess``, or PyYAML is missing, or the DUT lacks root or the
  required ``python3``, ``git``, ``sed``, ``awk``, and ``egrep`` programs.
- ``Functional.netperf`` — ``fuego/functional/test_netperf.py``. Reuses the
  netperf 2.7.0 build for the DUT and host netserver, runs the migrated
  random UDP_RR stress workload with 50 concurrent tests for five
  iterations, and validates the iteration markers. The host address can be
  overridden with ``FUEGO_HOST_IP``. Skips when ``FUEGO_TOOLCHAIN_ENV`` is
  unset.
- ``Benchmark.netperf`` — ``fuego/benchmark/test_netperf.py``. Uses the
  pinned upstream netperf 2.7.0 source, builds netperf for the DUT and
  netserver for the test host, runs the migrated TCP_STREAM and TCP_MAERTS
  workloads against the host peer, and evaluates the migrated
  ``reference.log`` thresholds. The host address can be overridden with
  ``FUEGO_HOST_IP``. Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.iperf`` — ``fuego/benchmark/test_iperf.py``. Uses the pinned
  upstream iperf 2.2.2 source, builds iperf for both the DUT and test host,
  runs the migrated unidirectional and bidirectional TCP tests against the
  host peer, and evaluates the migrated ``reference.log`` thresholds. The
  host address can be overridden with ``FUEGO_HOST_IP``. Skips when
  ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.iperf3`` — ``fuego/benchmark/test_iperf3.py``. Uses the pinned
  upstream iperf 3.22.2 source, builds iperf3 for both the DUT and test host,
  runs the migrated default, zerocopy, and UDP specs against the host peer,
  and evaluates the applicable migrated Fuego JSON criteria. The host address
  can be overridden with ``FUEGO_HOST_IP``. Skips when
  ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.netpipe`` — ``fuego/benchmark/test_netpipe.py``. Uses the
  pinned NetPIPE 3.7.1 source, builds ``NPtcp`` for both the DUT and the
  test host, starts the host peer with the shared ``host_peer`` helpers,
  runs the migrated TCP throughput benchmark, and evaluates the four Fuego
  size thresholds. The host address can be overridden with
  ``FUEGO_HOST_IP``. Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Functional.giflib`` — ``fuego/functional/test_giflib.py``. Uses upstream
  giflib 4.1.6, the last release that ships the complete legacy ``util/``
  tool set required by the Fuego test. It cross-compiles the 26 utilities
  statically with the SDK toolchain, deploys them with the migrated test
  images and script, and validates the 26 ``TEST-N OK/FAIL`` results. Skips
  when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Functional.boost`` — ``fuego/functional/test_boost.py``. Uses the pinned
  Fuego Boost example sources, applies the migrated Boost 1.84 portability
  patch, cross-compiles the 16 example programs with the SDK ``CXX`` and
  Boost libraries, stages the required Boost and compression runtime
  libraries from the SDK sysroot, and runs all 16 examples on the DUT with
  ``LD_LIBRARY_PATH``. It validates the 16 ``TEST-N OK/FAILED`` results.
  Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Functional.lwip`` — ``fuego/functional/test_lwip.py``. Uses the pinned
  upstream lwIP 2.2.1 source, builds the static lwIP stack with the migrated
  functional test applications (``httpd_test``, ``tftpd_test``,
  ``mdns_test``, ``snmp_test``, ``sntp_test``) through a CMake project and
  the SDK toolchain, and deploys them with the adapted test script and TFTP
  fixture. It validates the seven ``TEST-N OK/FAIL`` results. The test skips
  if the DUT lacks ``/dev/net/tun``, ``/sbin/ifconfig``, ``wget`` or
  ``tftp``. Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.Interbench`` — ``fuego/benchmark/test_interbench.py``. Uses the
  pinned upstream interbench v0.31 source, applies the migrated Fuego source
  patch and a Makefile fix for the cross link, builds ``interbench`` with the
  shared ``build_custom`` recipe, and runs the Fuego ``default``
  ``-L 1`` workload in a configurable disk-backed DUT directory (see
  ``resolve_target_data_dir()``). It parses the 26 group/load maximum
  latencies and evaluates the migrated Fuego ``reference.log`` thresholds.
  The optional ``FUEGO_INTERBENCH_RAM_KB`` environment variable passes ``-M``
  to limit the simulated RAM file size on targets with small disks. Skips
  when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Benchmark.IOzone`` — ``fuego/benchmark/test_iozone.py``. Uses the pinned
  upstream IOzone 3.511 source, builds ``iozone``, ``fileop``, and
  ``pit_server`` with the SDK toolchain (selecting the makefile architecture
  target for aarch64, arm, x86_64, or i686), and runs the Fuego ``default`` 2M
  filesystem benchmark in a configurable disk-backed DUT directory (see
  ``resolve_target_data_dir()``). It parses the ten Excel-text report metrics
  and evaluates the migrated Fuego criteria. Skips when ``FUEGO_TOOLCHAIN_ENV``
  is unset.
- ``Functional.scrashme`` — ``fuego/functional/test_scrashme.py``. Uses the
  pinned Fuego scrashme 1.0 source, applies the migrated aarch64 syscall-table
  patch, builds ``scrashme`` with the shared ``build_custom`` recipe and SDK
  toolchain, deploys it, and runs the Fuego ``default`` random mode with 100
  syscalls. Skips when ``FUEGO_TOOLCHAIN_ENV`` is unset.
- ``Functional.fontconfig`` — ``fuego/functional/test_fontconfig.py``. Fetches
  the pinned upstream fontconfig 2.16.0 source, extracts and adapts the
  upstream test script to use the DUT ``fc-list`` and ``fc-cache`` tools, and
  runs it in a temporary DUT directory. The expected output variant can be
  overridden with ``FUEGO_FONTCONFIG_EXPECTED``. Skips if ``fc-list`` or
  ``fc-cache`` is not installed on the DUT.
- ``Functional.tiff`` — ``fuego/functional/test_tiff.py``. Uses the pinned
  upstream libtiff 4.7.1 source, builds libtiff and the 12 required tools with
  the SDK toolchain, and deploys them with the migrated Fuego TIFF test
  images. It runs the 12 Fuego convert/inspect/transform cases and evaluates
  the migrated Fuego criteria (``default`` with ``min_pass: 12``). Skips when
  ``FUEGO_TOOLCHAIN_ENV`` is unset.

- ``Functional.bind`` — ``fuego/functional/test_bind.py``. Deploys the Fuego
  bind scripts, tests, and data, runs the 18 named/dig/chroot cases, and validates the parsed status results. Skips if required bind tools are not installed on the DUT.

- ``Functional.libxml`` — ``fuego/functional/test_libxml.py``. Deploys the Fuego
  xmlcatalog/xmllint test scripts, runs the seven cases, and validates the parsed status results. Skips if ``xmlcatalog`` or ``xmllint`` is not installed on the DUT.

- ``Functional.lvm`` — ``fuego/functional/test_lvm.py``. Deploys the Fuego
  lvm test scripts and board helper, runs the eight LVM command and service cases, and validates the parsed status results. Skips if ``lvm`` is not installed on the DUT.

- ``Functional.mcelog`` — ``fuego/functional/test_mcelog.py``. Deploys the Fuego
  mcelog test scripts, runs the two machine-check decoding cases, and validates the parsed status results. Skips if ``mcelog`` is not installed on the DUT.

- ``Functional.multipathd`` — ``fuego/functional/test_multipathd.py``. Deploys the Fuego
  multipathd test scripts and board helper, runs the four service, pidfile, and show cases, and validates the parsed status results. Skips if ``multipathd`` is not installed on the DUT.

- ``Functional.nscd`` — ``fuego/functional/test_nscd.py``. Deploys the Fuego
  nscd test scripts and board helper, runs the three service, pidfile, and syslog cases, and validates the parsed status results. Skips if ``nscd`` is not installed on the DUT.

- ``Functional.rpm`` — ``fuego/functional/test_rpm.py``. Deploys the Fuego
  rpm test scripts and sample RPM package, runs the three query and install cases, and validates the parsed status results. Skips if ``rpm`` is not installed on the DUT.

- ``Functional.samba`` — ``fuego/functional/test_samba.py``. Deploys the Fuego
  Samba test scripts, board helper, and configuration data, runs the six DUT and test-host Samba cases, and validates the parsed status results. Skips if ``samba``, ``expect``, ``smbclient``, or ``sed`` is not installed on the DUT.

- ``Functional.sysvinit`` — ``fuego/functional/test_sysvinit.py``. Deploys the Fuego
  sysvinit test scripts, runs the seven halt, last, mesg, shutdown, sulogin, utmpdump, and wall cases, and validates the parsed status results. Skips if required tools such as ``expect`` are not installed on the DUT.

- ``Functional.vconfig`` — ``fuego/functional/test_vconfig.py``. Deploys the Fuego
  vconfig test scripts, runs the six VLAN add, remove, flag, tag, and help cases, and validates the parsed status results. Skips if ``vconfig``, ``tcpdump``, or ``ping`` is not installed on the DUT.

- ``Benchmark.BF_power_test`` — ``fuego/benchmark/test_bf_power_test.py``.
  Skips because it requires board-farm power measurement support and the target
  stress workload.


- ``Benchmark.nuttx_prime_power`` —
  ``fuego/benchmark/test_nuttx_prime_power.py``. Skips because it requires
  NuttX/Spresense board tooling and kernel build support.


- ``Benchmark.reboot`` — ``fuego/benchmark/test_reboot.py``. Skips because
  reboot benchmarking requires board reboot control and persistent target
  storage.


- ``Functional.BF_serial_tx`` — ``fuego/functional/test_bf_serial_tx.py``.
  Skips because it requires the board-farm serial client and board serial
  configuration.


- ``Functional.arch_timer`` — ``fuego/functional/test_arch_timer.py``. Skips
  unless the board provides ARCH_TIMER_NAME and ARCH_TIMER_ID configuration.


- ``Functional.audio_playback_test`` —
  ``fuego/functional/test_audio_playback_test.py``. Checks for aplay and skips
  when audio playback hardware or board-farm transport is unavailable.


- ``Functional.cmt`` — ``fuego/functional/test_cmt.py``. Skips because it
  requires Renesas CMT hardware capability.


- ``Functional.hciattach`` — ``fuego/functional/test_hciattach.py``. Runs
  hciattach -l on the DUT and checks the TEST-1 result; skips if hciattach is
  missing.


- ``Functional.ipmi`` — ``fuego/functional/test_ipmi.py``. Checks for openipmi-
  helper and skips when IPMI hardware support is unavailable.


- ``Functional.nuttx_hello_world`` —
  ``fuego/functional/test_nuttx_hello_world.py``. Skips because it requires
  NuttX/Spresense board tooling and kernel build support.


- ``Functional.nuttx_prime`` — ``fuego/functional/test_nuttx_prime.py``. Skips
  because it requires NuttX/Spresense board tooling and kernel build support.


- ``Functional.raspi_kinstall`` — ``fuego/functional/test_raspi_kinstall.py``.
  Skips because it requires Raspberry Pi kernel build and installation support.


- ``Functional.reboot`` — ``fuego/functional/test_reboot.py``. Skips because
  reboot testing requires board reboot and power-control support.


- ``Functional.scifab`` — ``fuego/functional/test_scifab.py``. Skips unless the
  board provides SCI_NAME configuration for the serial interrupt check.


- ``Functional.sdhi_0`` — ``fuego/functional/test_sdhi_0.py``. Skips unless the
  board provides SDHI device and driver configuration.


- ``Functional.serial_rx`` — ``fuego/functional/test_serial_rx.py``. Skips
  because it requires a serial receive peer and board serial configuration.


- ``Functional.serial_rx_from_host`` —
  ``fuego/functional/test_serial_rx_from_host.py``. Skips because it requires
  host and DUT serial devices and baud-rate configuration.


- ``Functional.serial_tx`` — ``fuego/functional/test_serial_tx.py``. Skips
  because it requires a serial transmit peer and board serial configuration.


- ``Functional.sync_time_from_host`` —
  ``fuego/functional/test_sync_time_from_host.py``. Skips because it requires
  root clock-setting permission and host time synchronization.


- ``Functional.LTP_one_test`` — ``fuego/functional/test_ltp_one_test.py``.
  Skips because it requires a prebuilt LTP target tree and selected LTP test.


- ``Functional.autopkgtest`` — ``fuego/functional/test_autopkgtest.py``. Runs
  configured Debian autopkgtest packages on the DUT; skips unless the package
  list and autopkgtest tools are configured.


- ``Functional.ptest`` — ``fuego/functional/test_ptest.py``. Runs ptest-runner
  on the DUT and rejects FAIL/ERROR/XFAIL markers; skips if ptest-runner is
  unavailable.


- ``Functional.fsfuzz`` — ``fuego/functional/test_fsfuzz.py``. Skips because
  the upstream Fuego test definition is incomplete.


- ``Functional.mesa_demos`` — ``fuego/functional/test_mesa_demos.py``. Skips
  because the upstream Fuego test definition is incomplete.


- ``Functional.apertis_sanity_check`` —
  ``fuego/functional/test_apertis_sanity_check.py``. Skips because it fetches
  the Apertis test repository at build time and requires an Apertis target
  environment with systemd/dbus sanity-check prerequisites.


Build-test triage
~~~~~~~~~~~~~~~~~

The 25 non-build entries that are not Fuego framework self-tests are migrated
above as documented skips or target checks: hardware/board checks (19),
large-suite target wrappers (3), incomplete upstream placeholders (2), and the
Apertis sanity check (1). Fuego framework meta/self-tests (38 entries covering
batch, fuego_*, criteria/plots, reports, and other Fuego host framework
behavior) are dropped from this migration because they test the Fuego host
framework rather than the Labgrid/pytest DUT test path.

The remaining non-migrated tests require package or dependency builds:

- ``deferred/external-deps``: ``Benchmark.GLMark``, ``Benchmark.gtkperf``,
  ``Benchmark.x11perf``, ``Benchmark.blobsallad``, ``Functional.commonAPI_C++``,
  ``Functional.commonAPI_Dbus``, ``Functional.commonAPI_SomeIp``,
  ``Functional.vsomeip``, ``Functional.thrift``, ``Functional.neon``,
  ``Functional.libwebsocket``, ``Functional.pppd``, ``Functional.librsvg``,
  ``Functional.glib2``, and ``Functional.glib``. Prefer libraries already
  present in the SDK/target; otherwise pin and cross-build a dependency if
  feasible or keep the test deferred.
- ``deferred/large-suite``: ``Benchmark.kselftest_size``, ``Functional.LTP``,
  ``Functional.kselftest``, and ``Functional.kselftest_compile_install``.
- ``deferred/hardware``: ``Benchmark.backfire``, which builds an rt-tests
  kernel module workload and needs kernel-module privileges.
- ``deferred/privileged``: ``Functional.glibc``, which modifies
  ``/etc/nsswitch.conf`` and creates users and therefore needs a writable root
  filesystem.
- ``blocked/source-unavailable``: ``Benchmark.vuls`` and
  ``Functional.ft2demos``; ``blocked/malformed``: ``Benchmark.dbench4`` and
  ``Functional.kernel_build``.

Running framework tests
-----------------------

From the repository root with the local Labgrid virtual environment:

.. code-block:: bash

    source ~/labgrid-setup/.venv/bin/activate
    pytest -q fuego/tests/unit
