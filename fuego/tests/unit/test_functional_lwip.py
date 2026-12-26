# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.lwip logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.functional.test_lwip import (
    DATA_DIR,
    EXPECTED_CASES,
    LWIP_TEST_BINARIES,
    build_lwip,
    check_lwip_output,
    lwip_unavailable_reason,
)
from fuego.helpers.manifest import PackageSpec

_PASSING_OUTPUT = "\n".join(
    f"TEST-{index} OK" for index in range(1, 8)
)


def _package() -> PackageSpec:
    return PackageSpec(
        name="lwip",
        version="2.2.1",
        url="https://example.org/lwip-2.2.1.zip",
        sha256="6" * 64,
        build_system="custom",
        category="functional",
        fuego_name="Functional.lwip",
        metadata={"artifacts": list(LWIP_TEST_BINARIES)},
    )


class _FakeToolchain:
    def get(self, key: str, default: str | None = None) -> str | None:
        values = {
            "CC": (
                "aarch64-linux-gcc -mcpu=cortex-a76.cortex-a55 "
                "--sysroot=/sdk/sysroot"
            ),
            "CFLAGS": "-O2 -pipe",
            "LDFLAGS": "-Wl,-O1",
        }
        return values.get(key, default)

    def require(self, key: str) -> str:
        raise AssertionError(f"unexpected require({key})")


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.toolchain = _FakeToolchain()
        self.cmake_calls: list[dict[str, object]] = []
        self.staged: list[tuple[list[str], Path, Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "lwip"
        return self.source_dir

    def cmake(self, **kwargs) -> None:
        self.cmake_calls.append(kwargs)

    def stage_files(self, files, destination, *, base_dir=None) -> list[Path]:
        destination = Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        self.staged.append((list(files), destination, base_dir))
        staged = []
        for name in files:
            target = destination / Path(name).name
            target.write_bytes(b"binary")
            staged.append(target)
        return staged


class _FakeRunner:
    def __init__(self, returncodes: dict[str, int]) -> None:
        self.returncodes = returncodes

    def run(self, command: str):
        class _Result:
            ok = self.returncodes.get(command, 0) == 0

        return _Result()


def test_lwip_data_assets_present() -> None:
    assert (DATA_DIR / "CMakeLists.txt").is_file()
    assert (DATA_DIR / "lwipopts.h").is_file()
    assert (DATA_DIR / "run-tests.sh").is_file()
    assert (DATA_DIR / "tftp-Makefile").is_file()
    for name in LWIP_TEST_BINARIES:
        assert (DATA_DIR / "func_tests" / f"{name}.c").is_file()


def test_lwip_check_output() -> None:
    results = check_lwip_output(_PASSING_OUTPUT)
    assert results.passed == len(EXPECTED_CASES)
    assert results.failed == 0
    with pytest.raises(AssertionError, match="test4=FAIL"):
        check_lwip_output(_PASSING_OUTPUT.replace("TEST-4 OK", "TEST-4 FAIL"))
    missing = "\n".join(f"TEST-{index} OK" for index in range(1, 7))
    with pytest.raises(AssertionError, match="missing=\\['test7'\\]"):
        check_lwip_output(missing)


def test_lwip_unavailable_reason() -> None:
    all_ok = _FakeRunner({})
    assert lwip_unavailable_reason(all_ok) is None
    no_tun = _FakeRunner({"test -e /dev/net/tun": 1})
    assert lwip_unavailable_reason(no_tun) == (
        "/dev/net/tun is not available on the DUT"
    )
    no_tftp = _FakeRunner({"command -v tftp >/dev/null 2>&1": 1})
    assert lwip_unavailable_reason(no_tftp) == (
        "tftp is not installed on the DUT"
    )


def test_lwip_build_uses_cmake_project(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_lwip(context, _package())

    assert set(build.binaries) == set(LWIP_TEST_BINARIES)
    assert build.source_dir == source
    assert len(context.cmake_calls) == 1
    call = context.cmake_calls[0]
    assert call["source_dir"] == DATA_DIR
    assert call["build_dir"] == tmp_path / "work" / "build"
    assert call["toolchain_file"] == ""
    configure_args = list(call["configure_args"])
    assert f"-DLWIP_DIR={source}" in configure_args
    assert "-DCMAKE_C_COMPILER=aarch64-linux-gcc" in configure_args
    assert any(arg.startswith("-DCMAKE_C_FLAGS=") for arg in configure_args)
    assert context.staged == [
        (
            list(LWIP_TEST_BINARIES),
            tmp_path / "work" / "stage",
            tmp_path / "work" / "build",
        )
    ]
