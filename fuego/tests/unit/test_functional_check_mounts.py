# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.check_mounts logic."""
from __future__ import annotations

import shlex

import pytest

from fuego.functional.test_check_mounts import (
    SPECS,
    WARNING_HEADER,
    mount_baseline_path,
    run_check_mounts,
)
from fuego.helpers.target import TARGET_DATA_DIR_ENV


class _Result:
    def __init__(self, ok: bool, output: str = "") -> None:
        self.ok = ok
        self.stdout_text = output
        self.output = output


class _FakeRunner:
    def __init__(self, mounts: str) -> None:
        self.mounts = mounts
        self.files: dict[str, str] = {}

    def run(self, command: str, **_kwargs):
        if command.startswith("test -d ") and "test -w " in command:
            return _Result(True)
        if command == "mount":
            return _Result(True, self.mounts)
        if command.startswith("test -f "):
            path = shlex.split(command)[2]
            return _Result(path in self.files)
        return _Result(False)

    def run_check(self, command: str, **_kwargs):
        tokens = shlex.split(command)
        self.files[tokens[8]] = tokens[6]

    def read_text(self, path: str, **_kwargs) -> str:
        return self.files[path]


_SAMPLE_MOUNTS = (
    "sysfs on /sys type sysfs (rw)\n"
    "/dev/mmcblk0p13 on /data type ext4 (rw)\n"
)


def _configure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(TARGET_DATA_DIR_ENV, "/data")


def test_check_mounts_specs() -> None:
    assert list(SPECS) == ["save_baseline", "default"]


def test_check_mounts_save_then_compare(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure(monkeypatch)
    runner = _FakeRunner(_SAMPLE_MOUNTS)

    saved = run_check_mounts(runner, save_baseline=True)
    assert saved["result"] == (
        "ok 1 compare system mounted points with baseline data"
    )
    path = mount_baseline_path(runner)
    assert path == (
        "/data/fuego-baselines/"
        "Functional.check_mounts-default-baseline-data.txt"
    )
    assert runner.files[path] == _SAMPLE_MOUNTS.rstrip("\n")

    compared = run_check_mounts(runner, save_baseline=False)
    assert compared["result"] == (
        "ok 1 compare system mounted filesystems with baseline data"
    )


def test_check_mounts_detects_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure(monkeypatch)
    runner = _FakeRunner(_SAMPLE_MOUNTS)
    run_check_mounts(runner, save_baseline=True)
    runner.mounts = _SAMPLE_MOUNTS + "/dev/sda1 on /mnt type ext4 (rw)\n"

    with pytest.raises(AssertionError, match="expected one 'ok ' line"):
        run_check_mounts(runner, save_baseline=False)


def test_check_mounts_first_default_saves_warning_baseline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure(monkeypatch)
    runner = _FakeRunner(_SAMPLE_MOUNTS)

    with pytest.raises(AssertionError, match="expected one 'ok ' line"):
        run_check_mounts(runner, save_baseline=False)

    path = mount_baseline_path(runner)
    assert runner.files[path].startswith(WARNING_HEADER)
    assert runner.files[path].endswith(_SAMPLE_MOUNTS.rstrip("\n"))
