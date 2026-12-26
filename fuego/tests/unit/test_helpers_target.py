# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for target data directory discovery."""
from __future__ import annotations

import pytest

from fuego.helpers.target import (
    TARGET_DATA_DIR_ENV,
    resolve_baseline_dir,
    resolve_target_data_dir,
)


class _FakeRemoteRunner:
    def __init__(self, mounts: str, writable: set[str] | None = None) -> None:
        self.mounts = mounts
        self.writable = writable or set()
        self.commands: list[str] = []

    def run(self, command: str, **_kwargs):
        self.commands.append(command)

        class _Result:
            def __init__(self, ok: bool, output: str = "") -> None:
                self.ok = ok
                self.stdout_text = output

        if command == "cat /proc/mounts":
            return _Result(True, self.mounts)
        if command.startswith("test -d ") and "test -w " in command:
            path = command.split()[2].strip("'\"")
            return _Result(path in self.writable)
        return _Result(False)


def test_target_data_dir_uses_environment_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(TARGET_DATA_DIR_ENV, "/mnt/storage")
    runner = _FakeRemoteRunner("", writable={"/mnt/storage"})

    assert resolve_target_data_dir(runner) == "/mnt/storage"
    assert any("test -d" in command for command in runner.commands)


def test_target_data_dir_rejects_bad_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(TARGET_DATA_DIR_ENV, "/missing")
    runner = _FakeRemoteRunner("", writable=set())

    with pytest.raises(RuntimeError, match="FUEGO_TARGET_DATA_DIR"):
        resolve_target_data_dir(runner)


def test_target_data_dir_discovers_mount_points(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(TARGET_DATA_DIR_ENV, raising=False)
    mounts = """
sysfs /sys sysfs rw,nosuid 0 0
tmpfs /tmp tmpfs rw,nosuid 0 0
/dev/sda1 / ext4 ro,relatime 0 0
/dev/sda2 /factory ext4 rw,relatime 0 0
/dev/sda3 /data ext4 rw,relatime 0 0
"""
    runner = _FakeRemoteRunner(mounts, writable={"/factory", "/data"})

    assert resolve_target_data_dir(runner) == "/data"


def test_target_data_dir_falls_back_to_tmp(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(TARGET_DATA_DIR_ENV, raising=False)
    runner = _FakeRemoteRunner("", writable={"/tmp"})

    assert resolve_target_data_dir(runner) == "/tmp"


def test_baseline_dir_follows_target_data_dir(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(TARGET_DATA_DIR_ENV, "/data")
    runner = _FakeRemoteRunner("", writable={"/data"})

    assert resolve_baseline_dir(runner) == "/data/fuego-baselines"
