# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.cyclictest logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.benchmark.test_cyclictest import (
    SPECS,
    check_cyclictest_output,
)
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.rt_tests import build_rt_test

_SAMPLE_OUTPUT = """
T: 0 ( 1234) P:60 I:1000 C: 10000 Min:      1 Act:    2 Avg:      3 Max:      5
T: 1 ( 1235) P:60 I:1000 C: 10000 Min:      2 Act:    3 Avg:      7 Max:      9
"""


def _package() -> PackageSpec:
    return PackageSpec(
        name="cyclictest",
        version="2.11",
        url="https://example.org/rt-tests-2.11.tar.xz",
        sha256="e" * 64,
        build_system="custom",
        category="benchmark",
        fuego_name="Benchmark.cyclictest",
        metadata={"artifacts": ["cyclictest"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.commands: list[tuple[str, Path | None]] = []
        self.artifacts: list[list[str]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "cyclictest"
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


def test_cyclictest_specs_match_fuego() -> None:
    assert SPECS == {"default": "-S -p 60 -m -D 20 -i 1000 -q"}


def test_cyclictest_parse_and_check_output() -> None:
    metrics = check_cyclictest_output(_SAMPLE_OUTPUT)
    assert metrics == {
        "max_latency": 9.0,
        "min_latency": 1.0,
        "avg_latency": 5.0,
    }


def test_cyclictest_check_rejects_missing_and_high_latency() -> None:
    with pytest.raises(ValueError, match="latency rows not found"):
        check_cyclictest_output("cyclictest failed")
    with pytest.raises(AssertionError, match="rt-tests criteria failed"):
        check_cyclictest_output(
            "T: 0 ( 1234) P:60 I:1000 C: 1 Min: 1 Act: 2 Avg: 3 Max: 1001\n"
        )


def test_cyclictest_build_targets_cyclictest(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_rt_test(context, _package(), target="cyclictest")

    assert build.binary == tmp_path / "work" / "stage" / "cyclictest"
    command, cwd = context.commands[0]
    assert cwd == source
    assert command.endswith(" cyclictest")
    assert context.artifacts == [["cyclictest"]]
