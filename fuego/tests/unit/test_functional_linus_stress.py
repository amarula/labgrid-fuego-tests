# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.linus_stress logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.functional.test_linus_stress import (
    SPECS,
    build_linus_stress,
    check_linus_stress_output,
)
from fuego.helpers.manifest import PackageSpec


def _package() -> PackageSpec:
    return PackageSpec(
        name="linus_stress",
        version="1",
        url="https://example.org/linus_stress.tar.gz",
        sha256="a" * 64,
        build_system="make",
        category="functional",
        fuego_name="Functional.linus_stress",
        metadata={"artifacts": ["linus_stress"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.make_calls: list[tuple[list[str], Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "linus_stress"
        return self.source_dir

    def make(self, args=(), *, cwd=None, jobs=None, timeout=None, **kwargs) -> None:
        self.make_calls.append((list(args), cwd))

    def stage_files(self, files, destination, *, base_dir=None) -> list[Path]:
        destination = Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        staged = []
        for name in files:
            target = destination / Path(name).name
            target.write_bytes(b"binary")
            staged.append(target)
        return staged


def test_linus_stress_spec_and_output() -> None:
    assert SPECS == {"default": {"DIRTY": "4", "DIRTY_BG": "2"}}
    check_linus_stress_output("Writing chunk 1/1\nChecking chunk 1/1\n")
    with pytest.raises(AssertionError, match="corrupted"):
        check_linus_stress_output("Chunk 5 corrupted (0-100)\n")


def test_linus_stress_build_uses_make(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_linus_stress(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "linus_stress"
    assert context.make_calls == [([], source)]
