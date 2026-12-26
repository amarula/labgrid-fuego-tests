# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.sigwaittest logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.benchmark.test_sigwaittest import (
    SPECS,
    check_sigwaittest_output,
)
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.rt_tests import build_rt_test

_SAMPLE_OUTPUT = """
#1 -> #0, Min    3, Cur    4, Avg    5, Max    6
#3 -> #2, Min    1, Cur    2, Avg    7, Max    9
"""


def _package() -> PackageSpec:
    return PackageSpec(
        name="sigwaittest",
        version="2.11",
        url="https://example.org/rt-tests-2.11.tar.xz",
        sha256="f" * 64,
        build_system="custom",
        category="benchmark",
        fuego_name="Benchmark.sigwaittest",
        metadata={"artifacts": ["sigwaittest"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.commands: list[tuple[str, Path | None]] = []
        self.artifacts: list[list[str]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "sigwaittest"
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


def test_sigwaittest_specs_match_fuego() -> None:
    assert SPECS == {"default": "-a -t -p99 -i100 -d25 -l10000"}


def test_sigwaittest_parse_and_check_output() -> None:
    metrics = check_sigwaittest_output(_SAMPLE_OUTPUT)
    assert metrics == {
        "max_latency": 9.0,
        "min_latency": 1.0,
        "avg_latency": 6.0,
    }


def test_sigwaittest_check_rejects_missing_and_high_latency() -> None:
    with pytest.raises(ValueError, match="latency rows not found"):
        check_sigwaittest_output("sigwaittest failed")
    with pytest.raises(AssertionError, match="rt-tests criteria failed"):
        check_sigwaittest_output("#1 -> #0, Min 1, Cur 2, Avg 3, Max 101\n")


def test_sigwaittest_build_targets_sigwaittest(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_rt_test(context, _package(), target="sigwaittest")

    assert build.binary == tmp_path / "work" / "stage" / "sigwaittest"
    command, cwd = context.commands[0]
    assert cwd == source
    assert command.endswith(" sigwaittest")
    assert context.artifacts == [["sigwaittest"]]
