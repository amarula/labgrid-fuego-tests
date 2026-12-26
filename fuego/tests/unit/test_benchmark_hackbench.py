# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.hackbench logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.benchmark.test_hackbench import (
    SPECS,
    build_hackbench,
    check_hackbench_output,
    hackbench_command,
    load_reference_thresholds,
    parse_hackbench_output,
)
from fuego.helpers.manifest import PackageSpec

_SAMPLE_OUTPUT = """
Running in process mode with 10 groups using 40 file descriptors each (== 400 tasks)
Each sender will pass 100 messages of 100 bytes
Time: 12.345
"""


def _package() -> PackageSpec:
    return PackageSpec(
        name="hackbench",
        version="2.11",
        url="https://example.org/rt-tests-2.11.tar.xz",
        sha256="c" * 64,
        build_system="custom",
        category="benchmark",
        fuego_name="Benchmark.hackbench",
        metadata={"artifacts": ["hackbench"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.commands: list[tuple[str, Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "hackbench"
        return self.source_dir

    def run(self, command: str, *, cwd=None, timeout=None, **kwargs) -> None:
        self.commands.append((command, cwd))

    def stage_files(self, files, destination, *, base_dir=None) -> list[Path]:
        destination = Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        staged = []
        for name in files:
            target = destination / Path(name).name
            target.write_bytes(b"binary")
            staged.append(target)
        return staged


def test_hackbench_specs_match_fuego() -> None:
    assert SPECS == {
        "default": " ",
        "pipes": "--pipe",
        "threads": "--threads",
        "stress": "-s 1024 -l 2000 -g 100 -P --pipe",
    }
    assert hackbench_command(SPECS["default"]) == "./hackbench"
    assert hackbench_command(SPECS["pipes"]) == "./hackbench --pipe"


def test_hackbench_parse_and_check_output() -> None:
    metrics = parse_hackbench_output(_SAMPLE_OUTPUT)
    assert metrics == {"Time": 12.345}
    assert check_hackbench_output(_SAMPLE_OUTPUT) == metrics
    thresholds = load_reference_thresholds()
    assert thresholds == {"Time": ("le", 100.0)}


def test_hackbench_check_rejects_missing_and_slow_output() -> None:
    with pytest.raises(ValueError, match="time not found"):
        parse_hackbench_output("hackbench failed")
    with pytest.raises(AssertionError, match="Hackbench criteria failed"):
        check_hackbench_output("Time: 100.001\n")


def test_hackbench_build_overrides_make_toolchain(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_hackbench(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "hackbench"
    command, cwd = context.commands[0]
    assert cwd == source
    assert command.startswith("make ")
    assert "no_libcpupower=1" in command
    assert 'CC="${CC:-${CROSS_COMPILE:?}gcc}"' in command
    assert command.endswith(" hackbench")
