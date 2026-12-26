# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.bsdiff logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.functional.test_bsdiff import (
    DATA_DIR,
    EXPECTED_CASES,
    build_bsdiff,
    check_bsdiff_output,
)
from fuego.helpers.manifest import PackageSpec


def _passing_output() -> str:
    return "\n".join(f"TEST-{index} OK" for index in range(1, 4))


def _package() -> PackageSpec:
    return PackageSpec(
        name="bsdiff",
        version="4.3",
        url="https://example.org/bsdiff_4.3.orig.tar.gz",
        sha256="9" * 64,
        build_system="custom",
        category="functional",
        fuego_name="Functional.bsdiff",
        metadata={"artifacts": ["bsdiff", "bspatch"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.commands: list[tuple[str, Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "bsdiff"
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


def test_bsdiff_data_assets_present() -> None:
    assert (DATA_DIR / "13.bspatch.original").is_file()
    assert (DATA_DIR / "13.bspatch.modified").is_file()


def test_bsdiff_check_passes_and_detects_failure() -> None:
    results = check_bsdiff_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="test3=FAIL"):
        check_bsdiff_output(
            _passing_output().replace("TEST-3 OK", "TEST-3 FAIL")
        )
    missing = "\n".join(f"TEST-{index} OK" for index in range(1, 3))
    with pytest.raises(AssertionError, match="missing=\\['test3'\\]"):
        check_bsdiff_output(missing)


def test_bsdiff_build_compiles_both_tools(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_bsdiff(context, _package())

    assert build.bsdiff == tmp_path / "work" / "stage" / "bsdiff"
    assert build.bspatch == tmp_path / "work" / "stage" / "bspatch"
    command, cwd = context.commands[0]
    assert cwd == source
    assert "bsdiff.c" in command
    assert "bspatch.c" in command
    assert "-lbz2" in command
