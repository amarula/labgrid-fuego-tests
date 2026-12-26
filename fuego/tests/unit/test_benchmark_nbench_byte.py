# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.nbench_byte logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.benchmark.test_nbench_byte import (
    DATA_DIR,
    build_nbench,
    check_nbench_output,
    load_reference_thresholds,
    parse_nbench_output,
)
from fuego.helpers.manifest import PackageSpec

_TEST_ROWS = (
    ("NUMERIC SORT", 100.0, 10.0, 20.0),
    ("STRING SORT", 200.0, 11.0, 21.0),
    ("BITFIELD", 300.0, 12.0, 22.0),
    ("FP EMULATION", 400.0, 13.0, 23.0),
    ("FOURIER", 500.0, 14.0, 24.0),
    ("ASSIGNMENT", 600.0, 15.0, 25.0),
    ("IDEA", 700.0, 16.0, 26.0),
    ("HUFFMAN", 800.0, 17.0, 27.0),
    ("NEURAL NET", 900.0, 18.0, 28.0),
    ("LU DECOMPOSITION", 1000.0, 19.0, 29.0),
)

_SAMPLE_OUTPUT = "\n".join(
    [
        "TEST                : Iterations/sec.  : Old Index   : New Index",
        "--------------------:------------------:-------------:------------",
        *[
            f"{name:20}: {mean:20.5f}  : {old:9.2f}  : {new:9.2f}"
            for name, mean, old, new in _TEST_ROWS
        ],
        "BITFIELD            :      4.9304e+08  :      84.57  :      17.67",
        "==========================ORIGINAL BYTEMARK RESULTS==========================",
        "INTEGER INDEX       : 10.100",
        "FLOATING-POINT INDEX: 20.200",
        "==============================LINUX DATA BELOW===============================",
        "MEMORY INDEX        : 30.300",
        "INTEGER INDEX       : 40.400",
        "FLOATING-POINT INDEX: 50.500",
    ]
)


def _package() -> PackageSpec:
    return PackageSpec(
        name="nbench_byte",
        version="2.2.3",
        url="https://example.org/nbench-byte-2.2.3.tar.gz",
        sha256="5" * 64,
        build_system="make",
        category="benchmark",
        fuego_name="Benchmark.nbench_byte",
        metadata={
            "artifacts": ["nbench"],
            "runtime_files": ["COM.DAT", "NNET.DAT"],
        },
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.prepare_calls: list[Path | None] = []
        self.commands: list[tuple[str, Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "nbench_byte"
        self.prepare_calls.append(patch_root)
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


def test_nbench_parse_output() -> None:
    metrics = parse_nbench_output(_SAMPLE_OUTPUT)
    assert metrics["INDEX.INTEGER"] == 40.4
    assert metrics["INDEX.FLOATING-POINT"] == 50.5
    assert metrics["INDEX.MEMORY"] == 30.3
    assert metrics["TEST_GROUP1.NUMERIC_SORT"] == 20.0
    assert metrics["TEST_GROUP2.BITFIELD"] == 17.67
    assert metrics["TEST_GROUP1.LU_DECOMPOSITION"] == 29.0
    assert len(metrics) == 13
    assert check_nbench_output(_SAMPLE_OUTPUT) == metrics


def test_nbench_parse_handles_warning_lines() -> None:
    output = _SAMPLE_OUTPUT.replace(
        "FOURIER             :",
        "FOURIER             :\n** WARNING: unstable\n** WARNING: variance\n                    :",
    )
    assert parse_nbench_output(output)["TEST_GROUP2.FOURIER"] == 24.0


def test_nbench_thresholds_and_failures() -> None:
    thresholds = load_reference_thresholds()
    assert len(thresholds) == 13
    assert all(operator == "ge" and value == 0.0 for operator, value in thresholds.values())

    missing = "\n".join(
        line for line in _SAMPLE_OUTPUT.splitlines()
        if not line.startswith("MEMORY INDEX")
    )
    with pytest.raises(AssertionError, match="missing metrics: INDEX.MEMORY"):
        check_nbench_output(missing)


def test_nbench_build_applies_patch_and_uses_sdk(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    for name in ("COM.DAT", "NNET.DAT"):
        (source / name).write_text("data", encoding="utf-8")
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_nbench(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "nbench"
    assert [path.name for path in build.runtime_files] == ["COM.DAT", "NNET.DAT"]
    assert context.prepare_calls == [DATA_DIR]
    command, cwd = context.commands[0]
    assert cwd == source
    assert "pointer.h" in command
    assert "make " in command
    assert "-std=gnu89" in command
    assert "CC=" in command
    assert command.endswith(" nbench")
