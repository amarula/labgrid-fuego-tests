# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.himeno logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.benchmark.test_himeno import (
    DATA_DIR,
    build_himeno,
    check_himeno_output,
    load_reference_thresholds,
    parse_himeno_output,
)
from fuego.helpers.build import BuildError
from fuego.helpers.manifest import PackageSpec

_PASSING_OUTPUT = """
mimax = 129 mjmax = 65 mkmax = 65
cpu : 2.500000 sec.
Loop executed for 1 times
Gosa : 0.000000e+00
MFLOPS measured : 1234.567890
Score based on MMX Pentium 200MHz : 1234.5
"""


def _package() -> PackageSpec:
    return PackageSpec(
        name="himeno",
        version="2.0",
        url="https://example.org/himeno.tar.bz2",
        sha256="2" * 64,
        build_system="make",
        category="benchmark",
        fuego_name="Benchmark.himeno",
        metadata={"artifacts": ["bmt"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.commands: list[tuple[str, Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "himeno"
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


def test_himeno_parse_and_check_output() -> None:
    metrics = parse_himeno_output(_PASSING_OUTPUT)
    assert metrics == {"himeno": 1234.56789}
    assert check_himeno_output(_PASSING_OUTPUT) == metrics


def test_himeno_reference_thresholds() -> None:
    thresholds = load_reference_thresholds()
    assert thresholds == {"himeno": ("ge", 1.0)}
    assert (DATA_DIR / "reference.log").is_file()


def test_himeno_check_rejects_missing_and_low_score() -> None:
    with pytest.raises(ValueError, match="score not found"):
        parse_himeno_output("Himeno failed to run")

    low = _PASSING_OUTPUT.replace("1234.567890", "0.500000")
    with pytest.raises(AssertionError, match="Himeno criteria failed"):
        check_himeno_output(low)


def test_himeno_build_uses_make_with_sdk_flags(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_himeno(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "bmt"
    assert build.source_dir == source
    assert len(context.commands) == 1
    command, cwd = context.commands[0]
    assert cwd == source
    assert command.startswith("make ")
    assert "CC=" in command
    assert "CFLAGS=" in command
    assert "-O3" in command
    assert command.endswith(" bmt")


def test_himeno_build_rejects_missing_artifacts(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")
    package = PackageSpec(
        name="himeno",
        version="2.0",
        url="https://example.org/himeno.tar.bz2",
        sha256="2" * 64,
        build_system="make",
        metadata={},
    )
    with pytest.raises(BuildError, match="artifacts must be a non-empty list"):
        build_himeno(context, package)
