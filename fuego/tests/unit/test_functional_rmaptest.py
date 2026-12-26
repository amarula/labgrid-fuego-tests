# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.rmaptest logic."""
from __future__ import annotations

from pathlib import Path

from fuego.functional.test_rmaptest import (
    SPECS,
    build_rmaptest,
    rmaptest_command,
)
from fuego.helpers.manifest import PackageSpec


def _package() -> PackageSpec:
    return PackageSpec(
        name="rmaptest",
        version="1",
        url="https://example.org/rmaptest.tar.gz",
        sha256="7" * 64,
        build_system="make",
        category="functional",
        fuego_name="Functional.rmaptest",
        metadata={"artifacts": ["rmap-test"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.make_calls: list[tuple[list[str], Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "rmaptest"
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


def test_rmaptest_spec_and_command() -> None:
    assert SPECS == {
        "default": {
            "ITERATIONS": "100",
            "VMA": "100",
            "VMA_SIZE": "100",
            "TASKS": "100",
            "VMAS_FOR_PROCESS": "10",
        },
    }
    assert rmaptest_command(SPECS["default"]) == (
        "./rmap-test -h -i100 -n100 -s100 -t100 -V10 -v file1.dat"
    )


def test_rmaptest_build_uses_make(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_rmaptest(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "rmap-test"
    assert context.make_calls == [([], source)]
