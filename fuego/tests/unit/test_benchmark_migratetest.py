# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.migratetest logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.benchmark.test_migratetest import (
    SPECS,
    check_migratetest_output,
)
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.rt_tests import build_rt_test

_SAMPLE_OUTPUT = """
 Task 0 (prio 2) (pid 123):
   Max: 100 us
   Min: 20 us
   Tot: 500 us
   Avg: 50 us

 Task 1 (prio 3) (pid 124):
   Max: 300 us
   Min: 10 us
   Tot: 900 us
   Avg: 90 us
"""


def _package() -> PackageSpec:
    return PackageSpec(
        name="migratetest",
        version="2.11",
        url="https://example.org/rt-tests-2.11.tar.xz",
        sha256="4" * 64,
        build_system="custom",
        category="benchmark",
        fuego_name="Benchmark.migratetest",
        metadata={"artifacts": ["rt-migrate-test"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.commands: list[tuple[str, Path | None]] = []
        self.artifacts: list[list[str]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "migratetest"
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


def test_migratetest_specs_match_fuego() -> None:
    assert SPECS == {"default": "-l 10"}


def test_migratetest_parse_and_check_output() -> None:
    metrics = check_migratetest_output(_SAMPLE_OUTPUT)
    assert metrics == {
        "max_interval": 300.0,
        "min_interval": 10.0,
        "avg_interval": 70.0,
    }


def test_migratetest_check_rejects_missing_and_high_interval() -> None:
    with pytest.raises(ValueError, match="interval rows not found"):
        check_migratetest_output("rt-migrate-test failed")
    with pytest.raises(AssertionError, match="rt-tests criteria failed"):
        check_migratetest_output(
            "   Max: 30001 us\n   Min: 10 us\n   Avg: 70 us\n"
        )


def test_migratetest_build_targets_rt_migrate_test(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_rt_test(context, _package(), target="rt-migrate-test")

    assert build.binary == tmp_path / "work" / "stage" / "rt-migrate-test"
    command, cwd = context.commands[0]
    assert cwd == source
    assert command.endswith(" rt-migrate-test")
    assert context.artifacts == [["rt-migrate-test"]]
