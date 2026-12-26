# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.giflib logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.functional.test_giflib import (
    DATA_DIR,
    EXPECTED_CASES,
    GIFLIB_TOOLS,
    PIC_FILES,
    build_giflib,
    check_giflib_output,
    legacy_configure_host,
)
from fuego.helpers.manifest import PackageSpec

_PASSING_OUTPUT = "\n".join(
    f"TEST-{index} OK" for index in range(1, 27)
)


def _package() -> PackageSpec:
    return PackageSpec(
        name="giflib",
        version="4.1.6",
        url="https://example.org/giflib-4.1.6.tar.gz",
        sha256="4" * 64,
        build_system="autotools",
        category="functional",
        fuego_name="Functional.giflib",
        metadata={
            "artifacts": [f"util/{name}" for name in GIFLIB_TOOLS],
        },
    )


class _FakeToolchain:
    def dump_machine(self) -> str:
        return "aarch64-voyager-linux"


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.toolchain = _FakeToolchain()
        self.configure_calls: list[tuple[list[str], Path | None, str | None]] = []
        self.make_calls: list[tuple[list[str], Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "giflib"
        return self.source_dir

    def configure(self, args=(), *, cwd=None, host=None, timeout=None, **kwargs) -> None:
        self.configure_calls.append((list(args), cwd, host))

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


def test_giflib_assets_present() -> None:
    assert len(GIFLIB_TOOLS) == 26
    for name in PIC_FILES:
        assert (DATA_DIR / name).is_file()
    assert (DATA_DIR / "run-tests.sh").is_file()


def test_giflib_check_output() -> None:
    results = check_giflib_output(_PASSING_OUTPUT)
    assert results.passed == len(EXPECTED_CASES)
    assert results.failed == 0
    with pytest.raises(AssertionError, match="test26=FAIL"):
        check_giflib_output(_PASSING_OUTPUT.replace("TEST-26 OK", "TEST-26 FAIL"))
    missing = "\n".join(f"TEST-{index} OK" for index in range(1, 26))
    with pytest.raises(AssertionError, match="missing=\\['test26'\\]"):
        check_giflib_output(missing)


def test_giflib_configure_host() -> None:
    assert legacy_configure_host(_FakeToolchain()) == (
        "aarch64-unknown-linux-gnu"
    )


def test_giflib_build_uses_static_utilities(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_giflib(context, _package())

    assert set(build.binaries) == set(GIFLIB_TOOLS)
    assert build.binaries["gif2rgb"] == (
        tmp_path / "work" / "stage" / "gif2rgb"
    )
    assert build.source_dir == source
    assert context.configure_calls == [
        (
            [
                "--disable-shared",
                "--enable-static",
                "--disable-x11",
                "--disable-gl",
                "--disable-rle",
            ],
            source,
            "aarch64-unknown-linux-gnu",
        )
    ]
    assert context.make_calls == [([], source)]
