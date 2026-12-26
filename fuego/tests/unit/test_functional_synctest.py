# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.synctest logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.functional.test_synctest import (
    SPECS,
    build_synctest,
    check_synctest_output,
)
from fuego.helpers.manifest import PackageSpec


def _package() -> PackageSpec:
    return PackageSpec(
        name="synctest",
        version="1",
        url="https://example.org/synctest.tar.gz",
        sha256="6" * 64,
        build_system="make",
        category="functional",
        fuego_name="Functional.synctest",
        metadata={"artifacts": ["synctest"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.make_calls: list[tuple[list[str], Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "synctest"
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


def test_synctest_spec_and_output() -> None:
    assert SPECS == {"default": {"LEN": "30", "LOOP": "10"}}
    assert check_synctest_output("PASS : sync interrupted \n") == (
        "PASS : sync interrupted"
    )
    with pytest.raises(AssertionError, match="sync not interrupted"):
        check_synctest_output("FAIL : sync not interrupted \n")
    with pytest.raises(AssertionError, match="expected one PASS marker"):
        check_synctest_output("no marker\n")


def test_synctest_build_uses_make(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_synctest(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "synctest"
    assert context.make_calls == [([], source)]
