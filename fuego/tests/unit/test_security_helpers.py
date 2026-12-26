# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for read-only device security helpers."""
from __future__ import annotations

from typing import Any

import pytest

from fuego.helpers.run import RemoteRunner
from fuego.helpers.security import (
    find_mount,
    mode_has_world_access,
    parse_cmdline,
    parse_kernel_config,
    parse_lockdown,
    parse_ls_mode,
    parse_lsm,
    parse_mounts,
    parse_tainted,
    read_kernel_config,
    read_remote_text,
    read_uname,
    record_and_expect,
)


class _FakeCommand:
    def __init__(self, responses: dict[str, tuple[list[str], list[str], int]]) -> None:
        self.responses = responses
        self.commands: list[str] = []

    def run(self, command: str, timeout: float | None = None):
        self.commands.append(command)
        if command in self.responses:
            return self.responses[command]
        return [], ["not found"], 1


def test_parse_cmdline() -> None:
    params = parse_cmdline("console=ttyS0 ro root=/dev/mmcblk0p2 quiet selinux=0")
    assert params["console"] == "ttyS0"
    assert params["root"] == "/dev/mmcblk0p2"
    assert params["ro"] == ""
    assert params["selinux"] == "0"


def test_parse_mounts_and_find_mount() -> None:
    mounts = parse_mounts(
        "proc /proc proc rw,nosuid,nodev,noexec,relatime 0 0\n"
        "/dev/root / ext4 ro,relatime 0 0\n"
        "tmpfs /data\\040dir tmpfs rw,nosuid 0 0\n"
    )
    assert len(mounts) == 3
    root = find_mount(mounts, "/")
    assert root is not None
    assert root.fstype == "ext4"
    assert root.options == frozenset({"ro", "relatime"})
    data = find_mount(mounts, "/data dir")
    assert data is not None
    assert data.options == frozenset({"rw", "nosuid"})


def test_parse_lsm_and_lockdown() -> None:
    assert parse_lsm("lockdown,capability,yama,integrity,selinux\n") == (
        "lockdown",
        "capability",
        "yama",
        "integrity",
        "selinux",
    )
    active, modes = parse_lockdown(
        "[integrity] confidentiality none\n"
    )
    assert active == "integrity"
    assert modes == frozenset({"integrity", "confidentiality", "none"})


def test_parse_kernel_config() -> None:
    config = parse_kernel_config(
        "CONFIG_SECURITY=y\n"
        "# CONFIG_SECURITY_SELINUX is not set\n"
        "CONFIG_LSM=\"lockdown,yama,integrity,selinux\"\n"
        "# a comment\n"
    )
    assert config["CONFIG_SECURITY"] == "y"
    assert config["CONFIG_SECURITY_SELINUX"] == "n"
    assert config["CONFIG_LSM"] == "\"lockdown,yama,integrity,selinux\""


def test_parse_tainted() -> None:
    value, flags = parse_tainted("3072\n")
    assert value == 3072
    assert flags == ("out_of_tree_module", "unsigned_module")
    with pytest.raises(ValueError, match="invalid kernel taint"):
        parse_tainted("bad")


def test_parse_ls_mode_and_world_access() -> None:
    assert parse_ls_mode(
        "crw-r----- 1 root kmem 1, 1 Jan 1 00:00 /dev/mem"
    ) == "crw-r-----"
    assert not mode_has_world_access("crw-r-----")
    assert mode_has_world_access("crw-rw-r--")
    assert parse_ls_mode("not an ls line") is None


def test_record_and_expect(monkeypatch: pytest.MonkeyPatch) -> None:
    properties: list[tuple[str, Any]] = []

    def record(name: str, value: Any) -> None:
        properties.append((name, value))

    monkeypatch.setenv("FUEGO_SECURITY_EXPECT_LOCKDOWN", "integrity")
    record_and_expect(
        record,
        "lockdown",
        "integrity",
        env_var="FUEGO_SECURITY_EXPECT_LOCKDOWN",
    )
    assert properties == [("security.lockdown", "integrity")]
    with pytest.raises(AssertionError, match="FUEGO_SECURITY_EXPECT_LOCKDOWN"):
        record_and_expect(
            record,
            "lockdown",
            "none",
            env_var="FUEGO_SECURITY_EXPECT_LOCKDOWN",
        )


def test_remote_readers_and_kernel_config() -> None:
    config_lines = ["CONFIG_SECURITY=y", "# CONFIG_EVM is not set"]
    command = _FakeCommand(
        {
            "cat /proc/cmdline": (
                ["console=ttyS0 ro"],
                [],
                0,
            ),
            "uname -s && uname -r && uname -m": (
                ["Linux", "6.1.0", "aarch64"],
                [],
                0,
            ),
            "test -e /proc/config.gz": ([], [], 0),
            "gzip -dc /proc/config.gz": (config_lines, [], 0),
        }
    )
    runner = RemoteRunner(command)
    assert read_remote_text(runner, "/proc/cmdline") == "console=ttyS0 ro"
    assert read_remote_text(runner, "/missing") is None
    assert read_uname(runner) == ("Linux", "6.1.0", "aarch64")
    config = read_kernel_config(runner)
    assert config is not None
    assert config["CONFIG_SECURITY"] == "y"
    assert config["CONFIG_EVM"] == "n"
