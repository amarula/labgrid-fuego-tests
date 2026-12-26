# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.libtar logic."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from fuego.functional.test_libtar import (
    DATA_DIR,
    TEST_NAMES,
    build_libtar,
    load_criteria,
)
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.results import check_status_results

_PASSING_OUTPUT = "TEST-1 OK\nTEST-2 OK\nTEST-3 OK\n"


def _package() -> PackageSpec:
    return PackageSpec(
        name="libtar",
        version="1.2.20",
        url="https://example.org/libtar-1.2.20.tar.gz",
        sha256="7" * 64,
        build_system="autotools",
        category="functional",
        fuego_name="Functional.libtar",
        metadata={
            "artifacts": ["libtar/.libs/libtar", "lib/.libs/libtar.so.0"],
        },
    )


class _FakeToolchain:
    def get(self, key: str, default: str | None = None) -> str | None:
        if key == "CFLAGS":
            return "-O2"
        return default


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.toolchain = _FakeToolchain()
        self.run_calls: list[tuple[str, Path | None]] = []
        self.configure_calls: list[tuple[list[str], Path | None]] = []
        self.make_calls: list[tuple[list[str], Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "libtar"
        return self.source_dir

    def run(self, command: str, *, cwd=None, timeout=None, **kwargs) -> None:
        self.run_calls.append((command, cwd))

    def configure(self, args=(), *, cwd=None, host=None, timeout=None, **kwargs) -> None:
        self.configure_calls.append((list(args), cwd))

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


def test_libtar_criteria_and_status_check() -> None:
    criteria = load_criteria()
    assert criteria == json.loads(
        (DATA_DIR / "criteria.json").read_text(encoding="utf-8")
    )
    assert (DATA_DIR / "libtar-device.sh").is_file()
    status, result = check_status_results(
        _PASSING_OUTPUT,
        criteria,
        expected_cases=TEST_NAMES,
    )
    assert status.passed == 3
    assert result.passed


def test_libtar_check_detects_failure() -> None:
    with pytest.raises(AssertionError, match="Fuego criteria failed"):
        check_status_results(
            _PASSING_OUTPUT.replace("TEST-2 OK", "TEST-2 FAILED"),
            load_criteria(),
            expected_cases=TEST_NAMES,
        )


def test_libtar_build_autoreconf_and_gnu89(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_libtar(context, _package())

    assert set(build.binaries) == {"libtar", "libtar.so.0"}
    assert build.binaries["libtar"] == tmp_path / "work" / "stage" / "libtar"
    assert context.run_calls == [(
        "autoreconf --force --install",
        source,
    )]
    args, cwd = context.configure_calls[0]
    assert cwd == source
    assert args[0] == "CFLAGS=-O2 -std=gnu89"
    assert "--disable-static" in args
    assert context.make_calls == [([], source)]
