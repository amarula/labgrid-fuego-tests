Device security tests
=====================

The device-security suite contains read-only pytest/Labgrid checks for the
security posture of a Linux DUT. The checks use ``/proc`` and ``/sys`` directly
where possible, are independent of the target architecture, and skip explicitly
when a kernel interface or security feature is absent.

The suite is marked with the ``security`` pytest marker and lives under
``fuego/security/``:

- ``fuego/security/test_security_platform.py``: kernel release, machine, and
  canonical target architecture; kernel command line and boot arguments;
  kernel lockdown state from ``/sys/kernel/security/lockdown``; root mount
  flags and security filesystem mounts from ``/proc/mounts``; verified-boot
  and integrity indicators (read-only root, dm-verity, EFI, IMA, EVM, TPM
  presence); kernel taint value and decoded taint flags.
- ``fuego/security/test_security_kernel_hardening.py``: kernel hardening
  sysctls such as ``kptr_restrict``, ``dmesg_restrict``,
  ``perf_event_paranoid``, BPF/user-namespace controls, Yama ptrace scope,
  protected links, and module loading controls; kernel configuration options
  from ``/proc/config.gz`` or ``/boot/config-*`` when exposed, including
  common hardening options and arm64/arm/x86-specific options selected from
  the target architecture; sensitive device-node permissions for ``/dev/mem``,
  ``/dev/kmem``, and ``/dev/port``, where present nodes must not be
  world-accessible.

- ``fuego/security/test_security_selinux.py``: SELinux filesystem mount and
  active LSM list; enforcement mode and policy version; current process
  context and unconfined-domain reporting; kernel-log AVC denial reporting.
- ``fuego/security/test_security_optee.py``: OP-TEE character devices
  ``/dev/tee0`` and ``/dev/teepriv0`` and their permissions; OP-TEE
  character-device registration in ``/proc/devices`` and ``/sys/class/tee``;
  ``tee-supplicant`` process/binary availability when OP-TEE devices exist;
  ``xtest`` availability, version/help probing, and optional test-suite
  execution.

Shared read-only parsers and remote readers live in
``fuego/helpers/security.py``, ``fuego/helpers/selinux.py``, and
``fuego/helpers/optee.py``.

Expected security profile
-------------------------

Each check records observed values as ``security.*`` pytest properties. A
per-device expectation can be supplied through environment variables; when an
expectation variable is set, a mismatch fails the test:

.. code-block:: bash

    export FUEGO_SECURITY_EXPECT_ARCH=aarch64
    export FUEGO_SECURITY_EXPECT_ROOT_RO=1
    export FUEGO_SECURITY_EXPECT_LOCKDOWN=integrity
    export FUEGO_SECURITY_EXPECT_TAINTED=0
    export FUEGO_SECURITY_EXPECT_KPTR_RESTRICT=2
    export FUEGO_SECURITY_EXPECT_CONFIG_MODULE_SIG_FORCE=y
    export FUEGO_SECURITY_EXPECT_SELINUX=enforcing
    export FUEGO_SECURITY_EXPECT_SELINUX_POLICYVERS=33
    export FUEGO_SECURITY_EXPECT_SELINUX_UNCONFINED=0
    export FUEGO_SECURITY_EXPECT_SELINUX_AVC_DENIALS=0
    export FUEGO_SECURITY_EXPECT_OPTEE_CHAR_MAJOR=237
    export FUEGO_SECURITY_EXPECT_OPTEE_SUPPLICANT=1

Without expectation variables, the suite reports the observed device posture
and only fails on invalid formats or clearly unsafe conditions such as
world-accessible sensitive device nodes.

Running
-------

.. code-block:: bash

    pytest --lg-env /path/to/labgrid-env.yaml fuego/security -q -rs

OP-TEE xtest execution
~~~~~~~~~~~~~~~~~~~~~~

Read-only OP-TEE presence and permission checks run by default. Running
``xtest`` suites is opt-in because it exercises Trusted Applications and can be
long-running or stateful:

.. code-block:: bash

    export FUEGO_OPTEE_XTEST=1
    export FUEGO_OPTEE_XTEST_ARGS="--help"   # optional xtest arguments
    export FUEGO_OPTEE_XTEST_TIMEOUT=600

Safety
------

The phase-1 checks are read-only: they do not modify kernel settings, load
modules, change SELinux/AppArmor policy, reboot the DUT, or run exploit tests.
Later phases will add SELinux/LSM, OP-TEE/TPM, integrity, network, and crypto
checks using the same safety and profile conventions.
