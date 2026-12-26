# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.crashme logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.functional.test_crashme import (
    DATA_DIR,
    SPECS,
    build_crashme,
    check_crashme_output,
    crashme_command,
)
from fuego.helpers.manifest import PackageSpec


def _package() -> PackageSpec:
    return PackageSpec(
        name="crashme",
        version="2.4",
        url="https://example.org/crashme_2.4.tar.bz2",
        sha256="8" * 64,
        build_system="make",
        category="functional",
        fuego_name="Functional.crashme",
        metadata={"artifacts": ["crashme"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.prepare_calls: list[Path | None] = []
        self.make_calls: list[tuple[list[str], Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "crashme"
        self.prepare_calls.append(patch_root)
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


def test_crashme_spec_and_command() -> None:
    assert SPECS == {
        "default": {
            "NBYTES": "1000",
            "INC": "1000",
            "SRAND": "2",
            "NTRYS": "100",
            "NSUB": "3000",
        },
    }
    assert crashme_command(SPECS["default"]) == (
        "./crashme 1000.1000 2 100 3000 2"
    )


def test_crashme_check_output() -> None:
    assert check_crashme_output("          0 ...  3000\n") == "0 ... 3000"
    with pytest.raises(AssertionError, match="summary"):
        check_crashme_output("          0 ...  2999\n")


def test_crashme_build_applies_patch(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_crashme(context, _package())

    assert (DATA_DIR / "crashme_2.4-9.patch").is_file()
    assert build.binary == tmp_path / "work" / "stage" / "crashme"
    assert context.prepare_calls == [DATA_DIR]
    assert context.make_calls == [([], source)]
