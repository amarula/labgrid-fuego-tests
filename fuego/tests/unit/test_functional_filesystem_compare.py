# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.filesystem_compare logic."""
from __future__ import annotations

import shlex

import pytest

from fuego.functional.test_filesystem_compare import (
    SPECS,
    filesystem_baseline_path,
    run_filesystem_compare,
)
from fuego.helpers.target import TARGET_DATA_DIR_ENV


class _Result:
    def __init__(self, ok: bool, output: str = "") -> None:
        self.ok = ok
        self.stdout_text = output
        self.output = output


class _FakeRunner:
    def __init__(self, bin_listing: str) -> None:
        self.bin_listing = bin_listing
        self.files: dict[str, str] = {}

    def run(self, command: str, **_kwargs):
        if command.startswith("test -d ") and "test -w " in command:
            return _Result(True)
        if command == "ls -l /bin":
            return _Result(True, self.bin_listing)
        if command.startswith("test -f "):
            path = shlex.split(command)[2]
            return _Result(path in self.files)
        return _Result(False)

    def run_check(self, command: str, **_kwargs):
        tokens = shlex.split(command)
        self.files[tokens[8]] = tokens[6]

    def read_text(self, path: str, **_kwargs) -> str:
        return self.files[path]


_SAMPLE_LISTING = (
    "-rwxr-xr-x 1 root root 100 Jan  1 00:00 busybox\n"
    "lrwxrwxrwx 1 root root   7 Jan  1 00:00 sh -> busybox\n"
)


def _configure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(TARGET_DATA_DIR_ENV, "/data")


def test_filesystem_compare_specs() -> None:
    assert list(SPECS) == ["save_baseline", "default"]


def test_filesystem_compare_save_then_compare(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure(monkeypatch)
    runner = _FakeRunner(_SAMPLE_LISTING)

    saved = run_filesystem_compare(runner, save_baseline=True)
    assert saved["result"] == (
        "ok 1 compare /bin contents and permissions baseline saved"
    )
    path = filesystem_baseline_path(runner)
    assert path == (
        "/data/fuego-baselines/"
        "Functional.filesystem_compare-baseline-data.txt"
    )
    assert runner.files[path] == _SAMPLE_LISTING.rstrip("\n")

    compared = run_filesystem_compare(runner, save_baseline=False)
    assert compared["result"] == "ok 1 compare /bin contents and permissions"


def test_filesystem_compare_missing_and_changed_baseline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure(monkeypatch)
    runner = _FakeRunner(_SAMPLE_LISTING)
    with pytest.raises(AssertionError, match="Missing baseline results file"):
        run_filesystem_compare(runner, save_baseline=False)

    run_filesystem_compare(runner, save_baseline=True)
    runner.bin_listing = _SAMPLE_LISTING + "extra line\n"
    with pytest.raises(AssertionError, match="expected one 'ok ' line"):
        run_filesystem_compare(runner, save_baseline=False)
