# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.pi_tests logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.functional.test_pi_tests import (
    SPECS,
    build_pi_tests,
    check_pi_tests_output,
)
from fuego.helpers.manifest import PackageSpec


def _package() -> PackageSpec:
    return PackageSpec(
        name="functional_pi_tests",
        version="2.11",
        url="https://example.org/rt-tests-2.11.tar.xz",
        sha256="e" * 64,
        build_system="custom",
        category="functional",
        fuego_name="Functional.pi_tests",
        metadata={"artifacts": ["pi_stress"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.commands: list[tuple[str, Path | None]] = []
        self.artifacts: list[list[str]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "functional_pi_tests"
        return self.source_dir

    def run(self, command: str, *, cwd=None, timeout=None, **kwargs) -> None:
        self.commands.append((command, cwd))

    def stage_files(self, files, destination, *, base_dir=None) -> list[Path]:
        self.artifacts.append(list(files))
        destination = Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        staged = []
        for name in files:
            target = destination / Path(name).name
            target.write_bytes(b"binary")
            staged.append(target)
        return staged


def test_pi_tests_specs_match_fuego() -> None:
    assert SPECS == {"default": "--duration=60"}


def test_pi_tests_check_output() -> None:
    assert check_pi_tests_output("Total inversion performed: 42\n") == 42
    with pytest.raises(AssertionError, match="reported errors"):
        check_pi_tests_output(
            "ERROR: cannot set scheduling policy\n"
            "Total inversion performed: 1\n"
        )
    with pytest.raises(AssertionError, match="deadlock"):
        check_pi_tests_output(
            "WATCHDOG triggered: group 0 is deadlocked!\n"
            "Total inversion performed: 1\n"
        )
    with pytest.raises(AssertionError, match="total inversions"):
        check_pi_tests_output("pi_stress exited")


def test_pi_tests_build_targets_pi_stress(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_pi_tests(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "pi_stress"
    command, cwd = context.commands[0]
    assert cwd == source
    assert command.endswith(" pi_stress")
    assert context.artifacts == [["pi_stress"]]
