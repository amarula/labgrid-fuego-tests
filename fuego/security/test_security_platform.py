# SPDX-License-Identifier: Apache-2.0
"""Read-only device security platform checks."""
from __future__ import annotations

from typing import Any

import pytest

from fuego.helpers.architecture import canonical_arch_from_string
from fuego.helpers.run import RemoteRunner
from fuego.helpers.security import (
    find_mount,
    parse_cmdline,
    parse_lockdown,
    parse_mounts,
    parse_tainted,
    read_remote_text,
    read_uname,
    record_and_expect,
)

pytestmark = pytest.mark.security


def _require_linux(runner: RemoteRunner) -> tuple[str, str, str]:
    uname = read_uname(runner)
    if uname is None:
        pytest.skip("uname is not available on the DUT")
    system, release, machine = uname
    if system != "Linux":
        pytest.skip(f"security checks are Linux-only (system={system})")
    return system, release, machine


def test_platform_identity(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Record kernel release, machine, and canonical target architecture."""
    system, release, machine = _require_linux(fuego_runner)
    arch = canonical_arch_from_string(machine)
    record_property("security.system", system)
    record_and_expect(
        record_property,
        "kernel_release",
        release,
        env_var="FUEGO_SECURITY_EXPECT_KERNEL_RELEASE",
    )
    record_and_expect(
        record_property,
        "machine",
        machine,
        env_var="FUEGO_SECURITY_EXPECT_MACHINE",
    )
    record_and_expect(
        record_property,
        "arch",
        arch,
        env_var="FUEGO_SECURITY_EXPECT_ARCH",
    )
    assert arch


def test_kernel_cmdline(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Read and report kernel command-line security parameters."""
    _require_linux(fuego_runner)
    text = read_remote_text(fuego_runner, "/proc/cmdline")
    if text is None:
        pytest.skip("/proc/cmdline is not available on the DUT")
    params = parse_cmdline(text)
    assert text.strip()
    record_property("security.cmdline", " ".join(text.split()))
    record_property("security.cmdline_parameter_count", len(params))
    record_and_expect(
        record_property,
        "cmdline_ro",
        "1" if "ro" in params else "0",
        env_var="FUEGO_SECURITY_EXPECT_CMDLINE_RO",
    )
    record_property(
        "security.cmdline_selinux_disabled",
        "1" if params.get("selinux") == "0" else "0",
    )


def test_kernel_lockdown(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Read and validate the kernel lockdown state."""
    _require_linux(fuego_runner)
    text = read_remote_text(fuego_runner, "/sys/kernel/security/lockdown")
    if text is None:
        pytest.skip("/sys/kernel/security/lockdown is not available on the DUT")
    active, modes = parse_lockdown(text)
    if active is None or active not in modes:
        raise AssertionError(
            f"unexpected lockdown content: {text!r}"
        )
    record_and_expect(
        record_property,
        "lockdown_active",
        active,
        env_var="FUEGO_SECURITY_EXPECT_LOCKDOWN",
    )
    record_property("security.lockdown_modes", ",".join(sorted(modes)))


def test_filesystem_mounts(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Report root mount flags and security filesystem mounts."""
    _require_linux(fuego_runner)
    text = read_remote_text(fuego_runner, "/proc/mounts")
    if text is None:
        pytest.skip("/proc/mounts is not available on the DUT")
    mounts = parse_mounts(text)
    root = find_mount(mounts, "/")
    if root is None:
        raise AssertionError("root filesystem mount entry not found")
    record_property("security.mount_count", len(mounts))
    record_property("security.root_device", root.device)
    record_property("security.root_fstype", root.fstype)
    record_property("security.root_options", ",".join(sorted(root.options)))
    record_and_expect(
        record_property,
        "root_read_only",
        "1" if "ro" in root.options else "0",
        env_var="FUEGO_SECURITY_EXPECT_ROOT_RO",
    )
    for mountpoint, name in (
        ("/sys/kernel/security", "securityfs_mounted"),
        ("/sys/fs/selinux", "selinuxfs_mounted"),
    ):
        record_property(
            f"security.{name}",
            "1" if find_mount(mounts, mountpoint) else "0",
        )


def test_verified_boot_indicators(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Report available verified-boot and integrity indicators."""
    _require_linux(fuego_runner)
    cmdline_text = read_remote_text(fuego_runner, "/proc/cmdline") or ""
    mounts_text = read_remote_text(fuego_runner, "/proc/mounts") or ""
    cmdline = parse_cmdline(cmdline_text)
    mounts = parse_mounts(mounts_text)
    root = find_mount(mounts, "/")
    dm_names = fuego_runner.run(
        "for d in /sys/block/*/dm/name; do "
        '[ -r "$d" ] && cat "$d"; done 2>/dev/null || true',
        timeout=30.0,
    )
    dm_verity = any(
        "verity" in line.lower() for line in dm_names.stdout_text.splitlines()
    ) or "dm-verity" in cmdline
    indicators = {
        "root_read_only": bool(root and "ro" in root.options),
        "dm_verity": dm_verity,
        "efi_present": fuego_runner.exists("/sys/firmware/efi"),
        "ima_present": fuego_runner.exists("/sys/kernel/security/ima"),
        "evm_present": fuego_runner.exists("/sys/kernel/security/evm"),
        "tpm_present": fuego_runner.exists("/sys/class/tpm/tpm0"),
    }
    for name, present in indicators.items():
        record_property(
            f"security.verified_boot.{name}",
            "1" if present else "0",
        )
    record_and_expect(
        record_property,
        "verified_boot_any",
        "1" if any(indicators.values()) else "0",
        env_var="FUEGO_SECURITY_EXPECT_VERIFIED_BOOT",
    )


def test_kernel_taint(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Read kernel taint state and report taint flags."""
    _require_linux(fuego_runner)
    text = read_remote_text(fuego_runner, "/proc/sys/kernel/tainted")
    if text is None:
        pytest.skip("/proc/sys/kernel/tainted is not available on the DUT")
    value, flags = parse_tainted(text)
    record_and_expect(
        record_property,
        "tainted_value",
        value,
        env_var="FUEGO_SECURITY_EXPECT_TAINTED",
    )
    record_property("security.tainted_flags", ",".join(flags))
