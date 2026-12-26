# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.boost logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.functional.test_boost import (
    BOOST_BINARIES,
    DATA_DIR,
    EXPECTED_CASES,
    RUNTIME_LIBRARIES,
    build_boost,
    check_boost_output,
)
from fuego.helpers.manifest import PackageSpec

_PASSING_OUTPUT = "\n".join(
    f"TEST-{index} OK" for index in range(1, 17)
)


def _package() -> PackageSpec:
    return PackageSpec(
        name="boost",
        version="1",
        url="https://example.org/boost.tar.gz",
        sha256="5" * 64,
        build_system="custom",
        category="functional",
        fuego_name="Functional.boost",
        metadata={"artifacts": list(BOOST_BINARIES)},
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
        self.prepare_calls: list[Path | None] = []
        self.commands: list[tuple[str, Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "boost"
        self.prepare_calls.append(patch_root)
        return self.source_dir

    def run(self, command: str, *, cwd=None, timeout=None, **kwargs) -> None:
        self.commands.append((command, cwd))

    def stage_files(self, files, destination, *, base_dir=None) -> list[Path]:
        destination = Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        staged = []
        for name in files:
            target = destination / Path(name).name
            target.write_bytes(b"binary")
            staged.append(target)
        return staged


def test_boost_data_assets_present() -> None:
    assert (DATA_DIR / "boost-portability.patch").is_file()
    assert len(BOOST_BINARIES) == 16
    assert EXPECTED_CASES[-1] == "test16"
    assert "libboost_log.so.1.84.0" in RUNTIME_LIBRARIES


def test_boost_check_output() -> None:
    results = check_boost_output(_PASSING_OUTPUT)
    assert results.passed == 16
    assert results.failed == 0
    with pytest.raises(AssertionError, match="test9=FAIL"):
        check_boost_output(_PASSING_OUTPUT.replace("TEST-9 OK", "TEST-9 FAILED"))
    missing = "\n".join(f"TEST-{index} OK" for index in range(1, 16))
    with pytest.raises(AssertionError, match="missing=\\['test16'\\]"):
        check_boost_output(missing)


def test_boost_build_compiles_all_examples(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    sysroot = tmp_path / "sysroot"
    lib_dir = sysroot / "usr" / "lib"
    lib_dir.mkdir(parents=True)
    (lib_dir / "libboost_log.so.1.84.0").write_bytes(b"boost-log")

    context = _FakeBuildContext(source, tmp_path / "work", sysroot)

    build = build_boost(context, _package())

    assert set(build.binaries) == set(BOOST_BINARIES)
    assert build.binaries["boost-program-option"] == (
        tmp_path / "work" / "stage" / "boost-program-option"
    )
    assert build.source_dir == source
    assert context.prepare_calls == [DATA_DIR]
    assert len(context.commands) == 16
    for command, cwd in context.commands:
        assert cwd == source
        assert command.startswith("$CXX ")
        assert " -o boost-" in command
    assert "boost-program-options.c -lboost_program_options " in (
        context.commands[8][0]
    )
    assert build.runtime_libraries == {
        "libboost_log.so.1.84.0": (
            tmp_path / "work" / "runtime" / "libboost_log.so.1.84.0"
        )
    }
