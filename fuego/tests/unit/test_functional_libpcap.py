# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.libpcap logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.functional.test_libpcap import (
    DATA_DIR,
    EXPECTED_CASES,
    TEST_PROGRAMS,
    build_libpcap,
    check_libpcap_output,
)
from fuego.helpers.manifest import PackageSpec


def _passing_output() -> str:
    return "\n".join(
        f"TEST-{index} OK" for index in range(1, 8)
    )


def _package() -> PackageSpec:
    return PackageSpec(
        name="libpcap",
        version="1.11.1",
        url="https://example.org/libpcap-1.11.1.tar.xz",
        sha256="f" * 64,
        build_system="autotools",
        category="functional",
        fuego_name="Functional.libpcap",
        metadata={
            "artifacts": [f"testprogs/{name}" for name in TEST_PROGRAMS]
        },
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.configure_calls: list[tuple[list[str], Path | None]] = []
        self.make_calls: list[tuple[list[str], Path | None]] = []
        self.staged: list[list[str]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "libpcap"
        return self.source_dir

    def configure(self, args=(), *, cwd=None, host=None, timeout=None) -> None:
        self.configure_calls.append((list(args), cwd))

    def make(self, args=(), *, cwd=None, jobs=None, timeout=None, **kwargs) -> None:
        self.make_calls.append((list(args), cwd))

    def stage_files(self, files, destination, *, base_dir=None) -> list[Path]:
        self.staged.append(list(files))
        destination = Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        staged = []
        for name in files:
            target = destination / Path(name).name
            target.write_bytes(b"binary")
            staged.append(target)
        return staged


def test_libpcap_script_covers_all_cases() -> None:
    script = (DATA_DIR / "run-tests.sh").read_text(encoding="utf-8")
    assert len(TEST_PROGRAMS) == len(EXPECTED_CASES)
    for name in TEST_PROGRAMS:
        assert f"./{name}" in script
    for index in range(1, 8):
        assert f"TEST-{index} OK" in script
        assert f"TEST-{index} FAILED" in script


def test_libpcap_check_passes_and_detects_failure() -> None:
    results = check_libpcap_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="test4=FAIL"):
        check_libpcap_output(
            _passing_output().replace("TEST-4 OK", "TEST-4 FAILED")
        )
    with pytest.raises(AssertionError, match="missing=\\['test7'\\]"):
        check_libpcap_output(
            "\n".join(f"TEST-{index} OK" for index in range(1, 7))
        )


def test_libpcap_build_configures_and_makes_testprogs(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_libpcap(context, _package())

    assert build.stage_dir == tmp_path / "work" / "stage"
    assert tuple(build.binaries) == TEST_PROGRAMS
    configure_args, cwd = context.configure_calls[0]
    assert cwd == source
    assert "--disable-shared" in configure_args
    assert "--enable-static" in configure_args
    assert "--without-libnl" in configure_args
    assert context.make_calls == [
        (["libpcap.a", "testprogs"], source),
    ]
    assert context.staged == [
        [f"testprogs/{name}" for name in TEST_PROGRAMS],
    ]
