# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.deadlinetest logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.benchmark.test_deadlinetest import (
    SPECS,
    check_deadlinetest_output,
)
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.rt_tests import build_rt_test

_SAMPLE_OUTPUT = """
[1234]
max_time: 120us\tmin_time: 80us\tavg_time: 100us
[1235]
max_time: 300us\tmin_time: 70us\tavg_time: 110us
"""


def _package() -> PackageSpec:
    return PackageSpec(
        name="deadlinetest",
        version="2.11",
        url="https://example.org/rt-tests-2.11.tar.xz",
        sha256="5" * 64,
        build_system="custom",
        category="benchmark",
        fuego_name="Benchmark.deadlinetest",
        metadata={"artifacts": ["deadline_test"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.commands: list[tuple[str, Path | None]] = []
        self.artifacts: list[list[str]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "deadlinetest"
        return self.source_dir

    def run(self, command: str, *, cwd=None, timeout=None, **kwargs) -> None:
        self.commands.append((command, cwd))

    def stage_files(self, files, destination, *, base_dir=None) -> list[Path]:
        self.artifacts.append(list(files))
        destination = Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        staged = []
        for name in files:
            target = destination / Path(name).name
            target.write_bytes(b"binary")
            staged.append(target)
        return staged


def test_deadlinetest_specs_match_fuego() -> None:
    assert SPECS == {"default": "-t 4"}


def test_deadlinetest_parse_and_check_output() -> None:
    metrics = check_deadlinetest_output(_SAMPLE_OUTPUT)
    assert metrics == {
        "max_interval": 300.0,
        "min_interval": 70.0,
        "avg_interval": 105.0,
    }


def test_deadlinetest_check_rejects_missing_and_high_interval() -> None:
    with pytest.raises(ValueError, match="interval rows not found"):
        check_deadlinetest_output("deadline_test failed")
    with pytest.raises(AssertionError, match="rt-tests criteria failed"):
        check_deadlinetest_output(
            "max_time: 50001us\tmin_time: 10us\tavg_time: 20us\n"
        )


def test_deadlinetest_build_targets_deadline_test(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_rt_test(context, _package(), target="deadline_test")

    assert build.binary == tmp_path / "work" / "stage" / "deadline_test"
    command, cwd = context.commands[0]
    assert cwd == source
    assert command.endswith(" deadline_test")
    assert context.artifacts == [["deadline_test"]]
