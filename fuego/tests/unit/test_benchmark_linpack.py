# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.linpack logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.benchmark.test_linpack import (
    DATA_DIR,
    SPECS,
    build_linpack,
    check_linpack_output,
    load_reference_thresholds,
    parse_linpack_output,
)
from fuego.helpers.build import BuildError
from fuego.helpers.manifest import PackageSpec

_PASSING_OUTPUT = """
LINPACK benchmark, Double precision.
Machine precision:  15 digits.
Array size 200 X 200.
Average rolled and unrolled performance:

    Reps Time(s) DGEFA   DGESL  OVERHEAD    KFLOPS
----------------------------------------------------
    2048   0.61  76.83%   3.10%  20.07%  1000.000
    4096   1.21  76.79%   3.11%  20.10%  3000.000
"""


def _package() -> PackageSpec:
    return PackageSpec(
        name="linpack",
        version="2009-08-27",
        url="https://example.org/linpackc.new",
        sha256="1" * 64,
        source_type="file",
        build_system="custom",
        category="benchmark",
        fuego_name="Benchmark.linpack",
        metadata={"source_filename": "linpack.c"},
    )


class _FakeBuildContext:
    def __init__(self, source_root: Path, workdir: Path) -> None:
        self.source_root = source_root
        self.workdir = workdir
        self.prepare_calls: list[Path | None] = []
        self.commands: list[tuple[str, Path | None]] = []

    def prepare(
        self,
        package: PackageSpec,
        *,
        patch_root: Path | None = None,
    ) -> Path:
        assert package.name == "linpack"
        self.prepare_calls.append(patch_root)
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


def test_linpack_spec_matches_fuego() -> None:
    assert SPECS == {"default": ""}


def test_linpack_parse_and_check_output() -> None:
    metrics = parse_linpack_output(_PASSING_OUTPUT)
    assert metrics == {"linpack": 2000.0}
    assert check_linpack_output(_PASSING_OUTPUT) == metrics


def test_linpack_reference_thresholds() -> None:
    thresholds = load_reference_thresholds()
    assert thresholds == {"linpack": ("ge", 1.0)}
    assert (DATA_DIR / "reference.log").is_file()


def test_linpack_check_rejects_missing_rows_and_low_score() -> None:
    with pytest.raises(ValueError, match="KFLOPS rows not found"):
        parse_linpack_output("Linpack failed to run")

    low = _PASSING_OUTPUT.replace("1000.000", "0.200").replace("3000.000", "0.400")
    with pytest.raises(AssertionError, match="Linpack criteria failed"):
        check_linpack_output(low)


def test_linpack_build_applies_fuego_patch_and_compiles(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    source_dir.mkdir()
    (source_dir / "linpack.c").write_text("/* test */", encoding="utf-8")
    context = _FakeBuildContext(source_dir, tmp_path / "work")

    build = build_linpack(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "linpack"
    assert build.source_dir == source_dir
    assert context.prepare_calls == [DATA_DIR]
    assert len(context.commands) == 1
    command, cwd = context.commands[0]
    assert cwd == source_dir
    assert "-std=gnu89" in command
    assert "linpack.c" in command
    assert "-lm" in command
    assert "-o linpack" in command


def test_linpack_build_rejects_missing_source(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    source_dir.mkdir()
    context = _FakeBuildContext(source_dir, tmp_path / "work")
    with pytest.raises(BuildError, match="source file not found"):
        build_linpack(context, _package())
