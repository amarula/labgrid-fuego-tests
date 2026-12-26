# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.Stream logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.benchmark.test_stream import (
    STREAM_METRICS,
    build_stream,
    check_stream_output,
    load_reference_thresholds,
    parse_stream_output,
)
from fuego.helpers.build import BuildError
from fuego.helpers.manifest import PackageSpec

_PASSING_OUTPUT = """
STREAM version $Revision$
This system uses 8 bytes per DOUBLE PRECISION word.

Array size = 10000000 (elements), Offset = 0 (elements)
Memory per array = 76.3 MiB (= 0.1 GiB).
Total memory required = 228.9 MiB (= 0.2 GiB).
Each kernel will be executed 10 times.
 The *best* time for each kernel (excluding the first iteration)
 will be used to compute the reported bandwidth.

Your clock granularity/precision appears to be 1 microseconds.
Each test below will take on the order of 10328 microseconds.

Function    Best Rate MB/s  Avg time     Min time     Max time
Copy:           53544.6     0.001496     0.001495     0.001497
Scale:          53210.1     0.001507     0.001505     0.001509
Add:            58000.2     0.002070     0.002068     0.002073
Triad:          57500.0     0.002088     0.002086     0.002090
--------------------------------------------------------------------------
"""


def _package() -> PackageSpec:
    return PackageSpec(
        name="stream",
        version="5.10",
        url="https://example.org/stream.tar.gz",
        sha256="d" * 64,
        build_system="custom",
        category="benchmark",
        fuego_name="Benchmark.Stream",
        metadata={"source_file": "stream.c"},
    )


class _FakeBuildContext:
    def __init__(self, source_root: Path, workdir: Path) -> None:
        self.source_root = source_root
        self.workdir = workdir
        self.commands: list[tuple[str, Path | None]] = []

    def prepare(self, package: PackageSpec) -> Path:
        assert package.name == "stream"
        return self.source_root

    def run(self, command: str, *, cwd: Path | None = None, **kwargs) -> None:
        self.commands.append((command, cwd))

    def stage_files(
        self,
        files: list[str],
        destination: Path,
        *,
        base_dir: Path | None = None,
    ) -> list[Path]:
        destination.mkdir(parents=True, exist_ok=True)
        staged = []
        for name in files:
            target = destination / name
            target.write_bytes(b"")
            staged.append(target)
        return staged


def test_stream_parse_and_check_output() -> None:
    metrics = parse_stream_output(_PASSING_OUTPUT)
    assert metrics == {
        "Copy": 53544.6,
        "Scale": 53210.1,
        "Add": 58000.2,
        "Triad": 57500.0,
    }
    assert check_stream_output(_PASSING_OUTPUT) == metrics


def test_stream_reference_thresholds() -> None:
    thresholds = load_reference_thresholds()
    assert thresholds == {
        "Add": ("ge", 1.0),
        "Copy": ("ge", 1.0),
        "Scale": ("ge", 1.0),
        "Triad": ("ge", 1.0),
    }
    assert set(thresholds) == set(STREAM_METRICS)


def test_stream_checks_failed_validation_and_missing_metrics() -> None:
    with pytest.raises(AssertionError, match="validation failed"):
        check_stream_output(_PASSING_OUTPUT + "\nFailed Validation on array a[]\n")

    missing_copy = "\n".join(
        line for line in _PASSING_OUTPUT.splitlines() if not line.startswith("Copy:")
    )
    with pytest.raises(AssertionError, match="missing metrics: Copy"):
        check_stream_output(missing_copy)


def test_stream_checks_reference_threshold_failure() -> None:
    low_rate = _PASSING_OUTPUT.replace("53544.6", "0.5")
    with pytest.raises(AssertionError, match="STREAM criteria failed"):
        check_stream_output(low_rate)


def test_stream_build_uses_sdk_compiler(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    source_dir.mkdir()
    (source_dir / "stream.c").write_text("/* test */", encoding="utf-8")
    context = _FakeBuildContext(source_dir, tmp_path / "work")

    build = build_stream(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "stream_c.exe"
    assert build.source_dir == source_dir
    assert len(context.commands) == 1
    command, cwd = context.commands[0]
    assert cwd == source_dir
    assert "stream.c" in command
    assert "-o stream_c.exe" in command
    assert "CROSS_COMPILE" in command


def test_stream_build_rejects_missing_source(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    source_dir.mkdir()
    context = _FakeBuildContext(source_dir, tmp_path / "work")
    with pytest.raises(BuildError, match="source file not found"):
        build_stream(context, _package())
