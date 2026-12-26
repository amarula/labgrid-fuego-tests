# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.zlib logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.functional.test_zlib import (
    BINARIES,
    build_zlib,
    check_zlib_output,
    parse_zlib_results,
)
from fuego.helpers.build import BuildError
from fuego.helpers.manifest import PackageSpec

_PASSING_OUTPUT = """
uncompress(): hello, hello!
gzread(): hello, hello!
large_inflate(): OK
minigzip test OK
zlib test OK
"""


def _package() -> PackageSpec:
    return PackageSpec(
        name="zlib",
        version="1.4",
        url="https://example.org/zlib-1.4.tar.gz",
        sha256="c" * 64,
        build_system="custom",
        category="functional",
        fuego_name="Functional.zlib",
    )


class _FakeBuildContext:
    def __init__(self, source_root: Path, workdir: Path) -> None:
        self.source_root = source_root
        self.workdir = workdir
        self.commands: list[tuple[str, Path | None]] = []

    def prepare(self, package: PackageSpec) -> Path:
        assert package.name == "zlib"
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


def _populate_source(source_dir: Path) -> None:
    source_dir.mkdir(parents=True, exist_ok=True)
    (source_dir / "configure").write_text("#!/bin/sh\n", encoding="utf-8")
    (source_dir / "Makefile.in").write_text("# test\n", encoding="utf-8")


def test_zlib_parse_and_check_passing_output() -> None:
    results = parse_zlib_results(_PASSING_OUTPUT)
    assert results == {"minigzip": "PASS", "zlib": "PASS"}
    assert check_zlib_output(_PASSING_OUTPUT) == results


@pytest.mark.parametrize(
    ("old", "new", "match"),
    [
        ("minigzip test OK", "minigzip test FAILED", "minigzip test FAILED"),
        ("zlib test OK", "zlib test FAILED", "zlib test FAILED"),
        ("minigzip test OK\n", "", "missing successful cases: minigzip"),
        ("zlib test OK\n", "", "missing successful cases: zlib"),
    ],
)
def test_zlib_check_detects_failures(old: str, new: str, match: str) -> None:
    output = _PASSING_OUTPUT.replace(old, new)
    with pytest.raises(AssertionError, match=match):
        check_zlib_output(output)


def test_zlib_build_uses_configure_and_make(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    _populate_source(source_dir)
    context = _FakeBuildContext(source_dir, tmp_path / "work")

    build = build_zlib(context, _package())

    assert [build.example, build.minigzip] == [
        tmp_path / "work" / "stage" / "example",
        tmp_path / "work" / "stage" / "minigzip",
    ]
    assert build.source_dir == source_dir
    assert len(context.commands) == 1
    command, cwd = context.commands[0]
    assert cwd == source_dir
    assert command.startswith("./configure --static && make ")
    assert command.endswith(" example minigzip")
    assert "CC=" in command
    assert "CFLAGS=" in command
    assert "LDFLAGS=" in command
    assert BINARIES == ("example", "minigzip")


@pytest.mark.parametrize("missing_file", ["configure", "Makefile.in"])
def test_zlib_build_rejects_missing_build_files(tmp_path: Path, missing_file: str) -> None:
    source_dir = tmp_path / "src"
    _populate_source(source_dir)
    (source_dir / missing_file).unlink()
    context = _FakeBuildContext(source_dir, tmp_path / "work")
    with pytest.raises(BuildError, match="not found"):
        build_zlib(context, _package())
