# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.pixman logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.functional.test_pixman import (
    DATA_DIR,
    EXPECTED_CASES,
    PIXMAN_TESTS,
    build_pixman,
    check_pixman_output,
)
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.toolchain import ToolchainEnvironment


def _passing_output() -> str:
    return "\n".join(
        f"TEST-{index} OK" for index in range(1, len(EXPECTED_CASES) + 1)
    )


def _package() -> PackageSpec:
    return PackageSpec(
        name="pixman",
        version="0.46.4",
        url="https://example.org/pixman-0.46.4.tar.xz",
        sha256="c" * 64,
        build_system="custom",
        category="functional",
        fuego_name="Functional.pixman",
        metadata={"artifacts": list(PIXMAN_TESTS)},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path, toolchain) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.toolchain = toolchain
        self.commands: list[tuple[list[str], Path | None]] = []
        self.staged: list[list[str]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "pixman"
        return self.source_dir

    def run(self, command, *, cwd=None, timeout=None, **kwargs) -> None:
        self.commands.append((list(command), cwd))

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


def test_pixman_data_script_covers_all_cases() -> None:
    script = (DATA_DIR / "run-tests.sh").read_text(encoding="utf-8")
    assert len(PIXMAN_TESTS) == len(EXPECTED_CASES)
    for index in range(1, len(EXPECTED_CASES) + 1):
        assert f"TEST-{index} OK" in script
        assert f"TEST-{index} FAILED" in script


def test_pixman_check_passes_and_detects_failure() -> None:
    results = check_pixman_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="test14=FAIL"):
        check_pixman_output(
            _passing_output().replace("TEST-14 OK", "TEST-14 FAILED")
        )
    with pytest.raises(AssertionError, match="missing=\\['test30'\\]"):
        check_pixman_output(
            "\n".join(f"TEST-{index} OK" for index in range(1, 30))
        )


def test_pixman_build_invokes_meson_cross_build(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    toolchain = ToolchainEnvironment(
        script=Path("/fake/sdk"),
        provider=None,
        environment={
            "CC": "aarch64-test-gcc -mcpu=cortex-a55 --sysroot=/sysroot",
            "CFLAGS": "-O2",
            "AR": "aarch64-test-ar",
            "LDFLAGS": "-Wl,--as-needed",
            "OECORE_TARGET_SYSROOT": "/sysroot",
        },
        target_triple="aarch64-test-linux",
    )
    workdir = tmp_path / "work"
    context = _FakeBuildContext(source, workdir, toolchain)

    build = build_pixman(context, _package())

    cross = (workdir / "pixman-cross.ini").read_text(encoding="utf-8")
    assert "c = 'aarch64-test-gcc'" in cross
    assert "c_args = ['-mcpu=cortex-a55', '--sysroot=/sysroot', '-O2']" in cross
    assert "c_link_args = ['-Wl,--as-needed', '--sysroot=/sysroot']" in cross
    assert "cpu_family = 'aarch64'" in cross
    assert build.stage_dir == tmp_path / "work" / "stage"
    assert tuple(build.binaries) == PIXMAN_TESTS
    setup_command, cwd = context.commands[0]
    assert cwd == source
    assert setup_command[:5] == [
        "env",
        "-u",
        "OECORE_NATIVE_SYSROOT",
        "meson",
        "setup",
    ]
    assert "--cross-file=" in " ".join(setup_command)
    assert "-Dtests=enabled" in setup_command
    assert "-Ddefault_library=static" in setup_command
    assert context.commands[1][0] == [
        "env",
        "-u",
        "OECORE_NATIVE_SYSROOT",
        "meson",
        "compile",
        "-C",
        str(workdir / "build"),
    ]
    assert context.staged == [[f"test/{name}" for name in PIXMAN_TESTS]]
