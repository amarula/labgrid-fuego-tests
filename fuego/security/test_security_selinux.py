# SPDX-License-Identifier: Apache-2.0
"""Read-only SELinux security checks."""
from __future__ import annotations

from typing import Any

import pytest

from fuego.helpers.run import RemoteRunner
from fuego.helpers.security import (
    find_mount,
    parse_lsm,
    parse_mounts,
    read_remote_text,
    record_and_expect,
)
from fuego.helpers.selinux import (
    is_unconfined_context,
    parse_avc_denials,
    parse_selinux_context,
    parse_selinux_enforce,
    parse_selinux_policyvers,
)

pytestmark = pytest.mark.security


def _selinuxfs_mount(fuego_runner: RemoteRunner):
    text = read_remote_text(fuego_runner, "/proc/mounts")
    if text is None:
        pytest.skip("/proc/mounts is not available on the DUT")
    mounts = parse_mounts(text)
    entry = find_mount(mounts, "/sys/fs/selinux")
    if entry is None:
        pytest.skip("selinuxfs is not mounted at /sys/fs/selinux")
    return entry


def test_selinux_mount_and_lsm(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Check the SELinux filesystem mount and active LSM list."""
    entry = _selinuxfs_mount(fuego_runner)
    assert entry.fstype == "selinuxfs", (
        f"unexpected /sys/fs/selinux filesystem: {entry.fstype}"
    )
    record_property("security.selinux.fstype", entry.fstype)
    record_property(
        "security.selinux.mount_options",
        ",".join(sorted(entry.options)),
    )
    lsm_text = read_remote_text(fuego_runner, "/sys/kernel/security/lsm")
    if lsm_text is None:
        record_property("security.selinux.lsm_list", "unknown")
        return
    lsms = parse_lsm(lsm_text)
    record_property("security.selinux.lsm_list", ",".join(lsms))
    assert "selinux" in lsms, (
        f"selinuxfs is mounted but active LSMs are: {','.join(lsms)}"
    )


def test_selinux_enforcement(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Read SELinux enforcement mode and policy version."""
    _selinuxfs_mount(fuego_runner)
    enforce_text = read_remote_text(fuego_runner, "/sys/fs/selinux/enforce")
    if enforce_text is None:
        pytest.skip("/sys/fs/selinux/enforce is not available on the DUT")
    mode = parse_selinux_enforce(enforce_text)
    record_and_expect(
        record_property,
        "selinux_mode",
        mode,
        env_var="FUEGO_SECURITY_EXPECT_SELINUX",
    )
    policyvers_text = read_remote_text(
        fuego_runner,
        "/sys/fs/selinux/policyvers",
    )
    if policyvers_text is not None:
        version = parse_selinux_policyvers(policyvers_text)
        record_and_expect(
            record_property,
            "selinux_policyvers",
            version,
            env_var="FUEGO_SECURITY_EXPECT_SELINUX_POLICYVERS",
        )
    policy_probe = fuego_runner.run(
        "test -r /sys/fs/selinux/policy",
        timeout=15.0,
    )
    record_property(
        "security.selinux.policy_readable",
        "1" if policy_probe.ok else "0",
    )


def test_selinux_process_context(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Read the current process SELinux context."""
    _selinuxfs_mount(fuego_runner)
    text = read_remote_text(fuego_runner, "/proc/self/attr/current")
    if text is None:
        pytest.skip("/proc/self/attr/current is not available on the DUT")
    context = parse_selinux_context(text)
    unconfined = is_unconfined_context(context)
    record_property("security.selinux.context", context)
    record_and_expect(
        record_property,
        "selinux_unconfined",
        "1" if unconfined else "0",
        env_var="FUEGO_SECURITY_EXPECT_SELINUX_UNCONFINED",
    )


def test_selinux_avc_denials(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Report SELinux AVC denial lines from the kernel log."""
    _selinuxfs_mount(fuego_runner)
    if not fuego_runner.run(
        "command -v dmesg >/dev/null 2>&1",
        timeout=15.0,
    ).ok:
        pytest.skip("dmesg is not available on the DUT")
    result = fuego_runner.run("dmesg", timeout=30.0)
    if not result.ok:
        pytest.skip(f"dmesg failed: {result.output}")
    denials = parse_avc_denials(result.stdout_text)
    record_and_expect(
        record_property,
        "selinux_avc_denial_count",
        len(denials),
        env_var="FUEGO_SECURITY_EXPECT_SELINUX_AVC_DENIALS",
    )
    if denials:
        record_property(
            "security.selinux.first_avc_denial",
            denials[0][:300],
        )
