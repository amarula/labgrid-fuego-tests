# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.fs_mark logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.benchmark.test_fs_mark import (
    DATA_DIR,
    SPECS,
    build_fs_mark,
    check_fs_mark_output,
    fs_mark_command,
)
from fuego.helpers.manifest import PackageSpec

_SAMPLE_OUTPUT = """
# fs_mark  -d  . -n  1000 -s  1000000
#       Version 3.2, 1 thread(s) starting at Mon
#       Sync method: INBAND FSYNC: fsync() per file in write loop.

FSUse%        Count         Size    Files/sec     App Overhead
     3         1000      1000000        123.4            12345
"""


def _package() -> PackageSpec:
    return PackageSpec(
        name="fs_mark",
        version="3.2",
        url="https://example.org/fs_mark-3.2.tgz",
        sha256="b" * 64,
        build_system="make",
        category="benchmark",
        fuego_name="Benchmark.fs_mark",
        metadata={"artifacts": ["fs_mark"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.prepare_calls: list[Path | None] = []
        self.make_calls: list[tuple[list[str], Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "fs_mark"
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


def test_fs_mark_spec_and_command() -> None:
    assert SPECS == {"default": {"SIZE": "1000000", "COUNT": "1000"}}
    assert fs_mark_command(SPECS["default"]) == (
        "./fs_mark -d . -n 1000 -s 1000000"
    )


def test_fs_mark_parse_and_check_output() -> None:
    metrics = check_fs_mark_output(_SAMPLE_OUTPUT)
    assert metrics["fs_mark.FS_Mark"] == 123.4
    assert metrics["fs_mark.Count"] == 1000.0
    assert metrics["fs_mark.Size"] == 1000000.0
    with pytest.raises(ValueError, match="Not enough"):
        check_fs_mark_output("bad\n")
    with pytest.raises(AssertionError, match="criteria failed"):
        check_fs_mark_output(
            "     3         1000      1000000         10.0            12345\n"
        )


def test_fs_mark_build_applies_patch(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_fs_mark(context, _package())

    assert (DATA_DIR / "fs_mark-3.2-no-static.patch").is_file()
    assert build.binary == tmp_path / "work" / "stage" / "fs_mark"
    assert context.prepare_calls == [DATA_DIR]
    assert context.make_calls == [([], source)]
