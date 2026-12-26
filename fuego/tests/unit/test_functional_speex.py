# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.libspeex logic."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from fuego.functional.test_speex import (
    DATA_DIR,
    TEST_NAMES,
    build_speex,
    load_criteria,
)
from fuego.helpers.criteria import evaluate_criteria
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.results import check_status_results

_PASSING_OUTPUT = "TEST-1 OK\nTEST-2 OK\n"


def _package() -> PackageSpec:
    return PackageSpec(
        name="speex",
        version="1.2.1",
        url="https://example.org/speex-1.2.1.tar.gz",
        sha256="4" * 64,
        build_system="autotools",
        category="functional",
        fuego_name="Functional.libspeex",
        metadata={"artifacts": ["src/speexenc", "src/speexdec"]},
    )


class _FakeToolchain:
    def __init__(self, sysroot: Path) -> None:
        self.sysroot = sysroot

    def get(self, key: str, default: str | None = None) -> str | None:
        if key == "OECORE_TARGET_SYSROOT":
            return str(self.sysroot)
        return default


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path, sysroot: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.toolchain = _FakeToolchain(sysroot)
        self.configure_calls: list[tuple[list[str], Path | None]] = []
        self.make_calls: list[tuple[list[str], Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "speex"
        return self.source_dir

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


def _make_sysroot(tmp_path: Path) -> Path:
    sysroot = tmp_path / "sysroot"
    lib_dir = sysroot / "usr" / "lib"
    lib_dir.mkdir(parents=True)
    (lib_dir / "libspeexdsp.so.1").write_bytes(b"speexdsp")
    (lib_dir / "libogg.so.0").write_bytes(b"ogg")
    return sysroot


def test_speex_criteria_and_status_check() -> None:
    criteria = load_criteria()
    assert criteria == json.loads(
        (DATA_DIR / "criteria.json").read_text(encoding="utf-8")
    )
    status, result = check_status_results(
        _PASSING_OUTPUT,
        criteria,
        expected_cases=TEST_NAMES,
    )
    assert status.passed == 2
    assert status.failed == 0
    assert result.passed
    assert evaluate_criteria(
        criteria,
        counts={"default": {"pass": 2, "fail": 0}},
    ).passed
    assert (DATA_DIR / "1.wav").is_file()
    assert (DATA_DIR / "speex-device.sh").is_file()


def test_speex_check_detects_failure() -> None:
    failing = _PASSING_OUTPUT.replace("TEST-2 OK", "TEST-2 FAILED")
    with pytest.raises(AssertionError, match="Fuego criteria failed"):
        check_status_results(
            failing,
            load_criteria(),
            expected_cases=TEST_NAMES,
        )


def test_speex_build_uses_static_autotools(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    source_dir.mkdir()
    sysroot = _make_sysroot(tmp_path)
    context = _FakeBuildContext(source_dir, tmp_path / "work", sysroot)

    build = build_speex(context, _package())

    assert set(build.binaries) == {
        "speexenc",
        "speexdec",
        "libspeexdsp.so.1",
        "libogg.so.0",
    }
    assert build.binaries["speexenc"] == tmp_path / "work" / "stage" / "speexenc"
    assert build.binaries["libspeexdsp.so.1"] == (
        tmp_path / "work" / "runtime" / "libspeexdsp.so.1"
    )
    assert build.source_dir == source_dir
    assert context.configure_calls == [
        (["--disable-shared", "--enable-static"], source_dir)
    ]
    assert context.make_calls == [([], source_dir)]
