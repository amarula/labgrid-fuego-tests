# SPDX-License-Identifier: Apache-2.0
"""Read-only kernel hardening checks."""
from __future__ import annotations

from typing import Any

import pytest

from fuego.helpers.architecture import canonical_arch_from_string
from fuego.helpers.run import RemoteRunner
from fuego.helpers.security import (
    mode_has_world_access,
    parse_ls_mode,
    read_kernel_config,
    read_remote_text,
    read_uname,
    record_and_expect,
)

pytestmark = pytest.mark.security

HARDENING_SYSCTLS = (
    ("kptr_restrict", "/proc/sys/kernel/kptr_restrict"),
    ("dmesg_restrict", "/proc/sys/kernel/dmesg_restrict"),
    ("perf_event_paranoid", "/proc/sys/kernel/perf_event_paranoid"),
    ("unprivileged_bpf_disabled", "/proc/sys/kernel/unprivileged_bpf_disabled"),
    ("unprivileged_userns_clone", "/proc/sys/kernel/unprivileged_userns_clone"),
    ("ptrace_scope", "/proc/sys/kernel/yama/ptrace_scope"),
    ("modules_disabled", "/proc/sys/kernel/modules_disabled"),
    ("kexec_load_disabled", "/proc/sys/kernel/kexec_load_disabled"),
    ("randomize_va_space", "/proc/sys/kernel/randomize_va_space"),
    ("io_uring_disabled", "/proc/sys/kernel/io_uring_disabled"),
    ("unprivileged_userfaultfd", "/proc/sys/vm/unprivileged_userfaultfd"),
    ("protected_regular", "/proc/sys/fs/protected_regular"),
    ("protected_symlinks", "/proc/sys/fs/protected_symlinks"),
    ("protected_hardlinks", "/proc/sys/fs/protected_hardlinks"),
    ("protected_fifos", "/proc/sys/fs/protected_fifos"),
)
COMMON_CONFIG_OPTIONS = (
    "CONFIG_SECURITY",
    "CONFIG_SECURITY_SELINUX",
    "CONFIG_SECURITY_APPARMOR",
    "CONFIG_SECURITY_LOCKDOWN_LSM",
    "CONFIG_SECURITY_YAMA",
    "CONFIG_LSM",
    "CONFIG_MODULE_SIG",
    "CONFIG_MODULE_SIG_FORCE",
    "CONFIG_MODULE_SIG_ALL",
    "CONFIG_STRICT_DEVMEM",
    "CONFIG_IO_STRICT_DEVMEM",
    "CONFIG_DEVMEM",
    "CONFIG_RANDOMIZE_BASE",
    "CONFIG_STACKPROTECTOR",
    "CONFIG_STACKPROTECTOR_STRONG",
    "CONFIG_HARDENED_USERCOPY",
    "CONFIG_FORTIFY_SOURCE",
    "CONFIG_INIT_ON_ALLOC_DEFAULT_ON",
    "CONFIG_INIT_ON_FREE_DEFAULT_ON",
    "CONFIG_DM_VERITY",
    "CONFIG_IMA",
    "CONFIG_EVM",
    "CONFIG_STRICT_KERNEL_RWX",
    "CONFIG_STRICT_MODULE_RWX",
)
ARCH_CONFIG_OPTIONS = {
    "aarch64": (
        "CONFIG_ARM64_PTR_AUTH",
        "CONFIG_ARM64_BTI",
        "CONFIG_ARM64_PAN",
        "CONFIG_UNMAP_KERNEL_AT_EL0",
        "CONFIG_HARDEN_BRANCH_PREDICTOR",
    ),
    "arm": ("CONFIG_CPU_SW_DOMAIN_PAN",),
    "x86_64": (
        "CONFIG_X86_SMAP",
        "CONFIG_X86_SMEP",
        "CONFIG_RETPOLINE",
        "CONFIG_X86_KERNEL_IBT",
    ),
    "i686": (
        "CONFIG_X86_SMAP",
        "CONFIG_X86_SMEP",
        "CONFIG_RETPOLINE",
        "CONFIG_X86_KERNEL_IBT",
    ),
}
SENSITIVE_DEVICE_NODES = ("/dev/mem", "/dev/kmem", "/dev/port")


@pytest.mark.parametrize(
    ("name", "path"),
    HARDENING_SYSCTLS,
    ids=[name for name, _path in HARDENING_SYSCTLS],
)
def test_security_sysctl(
    name: str,
    path: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Read one kernel hardening sysctl when exposed."""
    text = read_remote_text(fuego_runner, path)
    if text is None:
        pytest.skip(f"{path} is not available on the DUT")
    value = text.strip()
    if not value:
        pytest.skip(f"{path} returned an empty value")
    record_and_expect(
        record_property,
        f"sysctl.{name}",
        value,
        env_var=f"FUEGO_SECURITY_EXPECT_{name.upper()}",
    )


def test_security_kernel_config(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Report relevant kernel hardening configuration options."""
    uname = read_uname(fuego_runner)
    if uname is None:
        pytest.skip("uname is not available on the DUT")
    system, _release, machine = uname
    if system != "Linux":
        pytest.skip(f"security checks are Linux-only (system={system})")
    config = read_kernel_config(fuego_runner)
    if config is None:
        pytest.skip("kernel configuration is not exposed on the DUT")
    arch = canonical_arch_from_string(machine)
    options = COMMON_CONFIG_OPTIONS + ARCH_CONFIG_OPTIONS.get(arch, ())
    for option in options:
        value = config.get(option, "unset")
        record_and_expect(
            record_property,
            f"kernel_config.{option}",
            value,
            env_var=f"FUEGO_SECURITY_EXPECT_{option}",
        )
    record_property("security.kernel_config_option_count", len(config))


def test_security_sensitive_device_nodes(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Check that sensitive device nodes are absent or not world-accessible."""
    probe = fuego_runner.run(
        "command -v ls >/dev/null 2>&1",
        timeout=15.0,
    )
    if not probe.ok:
        pytest.skip("ls is not available on the DUT")
    nodes = " ".join(SENSITIVE_DEVICE_NODES)
    result = fuego_runner.run(
        f"ls -ld {nodes} 2>/dev/null || true",
        timeout=30.0,
    )
    modes: dict[str, str] = {}
    for line in result.stdout_text.splitlines():
        mode = parse_ls_mode(line)
        if mode is None:
            continue
        path = line.split()[-1]
        modes[path] = mode
    for node in SENSITIVE_DEVICE_NODES:
        mode = modes.get(node)
        name = node.rsplit("/", 1)[-1]
        if mode is None:
            record_property(f"security.device_node.{name}", "absent")
            continue
        record_property(f"security.device_node.{name}", mode)
        assert not mode_has_world_access(mode), (
            f"{node} has world permissions: {mode}"
        )
