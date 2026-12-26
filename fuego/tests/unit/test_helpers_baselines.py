# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for persistent DUT baseline helpers."""
from __future__ import annotations

import shlex

import pytest

from fuego.helpers.baselines import (
    check_ok_output,
    format_diff,
    read_baseline,
    write_baseline,
)


class _Result:
    def __init__(self, ok: bool, output: str = "") -> None:
        self.ok = ok
        self.stdout_text = output
        self.output = output


class _FakeRunner:
    def __init__(self) -> None:
        self.files: dict[str, str] = {}

    def run(self, command: str, **_kwargs):
        if command.startswith("test -f "):
            path = shlex.split(command)[2]
            return _Result(path in self.files)
        return _Result(False)

    def run_check(self, command: str, **_kwargs):
        tokens = shlex.split(command)
        assert tokens[:2] == ["mkdir", "-p"]
        assert tokens[3:6] == ["&&", "printf", "%s"]
        assert tokens[7] == ">"
        self.files[tokens[8]] = tokens[6]

    def read_text(self, path: str, **_kwargs) -> str:
        return self.files[path]


def test_baseline_write_and_read_round_trip() -> None:
    runner = _FakeRunner()
    assert read_baseline(runner, "/data/fuego-baselines/sample.txt") is None

    write_baseline(runner, "/data/fuego-baselines/sample.txt", "one\ntwo")

    assert read_baseline(runner, "/data/fuego-baselines/sample.txt") == (
        "one\ntwo"
    )


def test_baseline_format_diff() -> None:
    diff = format_diff("line1\nline2", "line1\nchanged", "baseline", "current")
    assert "--- baseline" in diff
    assert "+++ current" in diff
    assert "-line2" in diff
    assert "+changed" in diff


def test_baseline_check_ok_output() -> None:
    check_ok_output("message\nok 1 compare\n", test_name="demo")
    with pytest.raises(AssertionError, match="expected one 'ok ' line"):
        check_ok_output("not ok 1 compare\n", test_name="demo")
    with pytest.raises(AssertionError, match="expected one 'ok ' line"):
        check_ok_output("ok 1 first\nok 1 second\n", test_name="demo")
