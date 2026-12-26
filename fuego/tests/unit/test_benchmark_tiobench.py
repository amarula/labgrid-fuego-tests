# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.tiobench logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.benchmark.test_tiobench import (
    DATA_DIR,
    build_tiobench,
    check_tiobench_output,
    load_reference_thresholds,
    parse_tiotest_rates,
)
from fuego.helpers.manifest import PackageSpec

_SAMPLE_OUTPUT = """
Tiotest results for 4 concurrent io threads:
,----------------------------------------------------------------------.
| Item                  | Time     | Rate         | Usr CPU  | Sys CPU |
+-----------------------+----------+--------------+----------+---------+
| Write          40 MBs |    0.0 s | 100.500 MB/s | 1459.2 %  |   4.5 % |
| Random Write   16 MBs |    0.0 s | 200.500 MB/s |   0.7 %  | 1232.1 % |
| Read           40 MBs |    0.0 s | 300.500 MB/s | 1379.5 %  |   1.0 % |
| Random Read    16 MBs |    0.0 s | 400.500 MB/s | 1074.2 %  |   2.7 % |
`----------------------------------------------------------------------'
"""


def _package() -> PackageSpec:
    return PackageSpec(
        name="tiobench",
        version="0.3.3",
        url="https://example.org/tiobench-0.3.3.tar.gz",
        sha256="b" * 64,
        build_system="make",
        category="benchmark",
        fuego_name="Benchmark.tiobench",
        metadata={"artifacts": ["tiotest"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.prepare_calls: list[Path | None] = []
        self.commands: list[tuple[str, Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "tiobench"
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


def test_tiobench_parse_and_check_output() -> None:
    rates = parse_tiotest_rates(_SAMPLE_OUTPUT)
    assert rates == {
        "Write": 100.5,
        "Random Write": 200.5,
        "Read": 300.5,
        "Random Read": 400.5,
    }
    metrics = check_tiobench_output(_SAMPLE_OUTPUT, _SAMPLE_OUTPUT)
    assert metrics["Write.Synchronous"] == 100.5
    assert metrics["Write.Sequential_Random"] == 200.5
    assert len(metrics) == 8
    thresholds = load_reference_thresholds()
    assert len(thresholds) == 8


def test_tiobench_check_rejects_missing_and_low_rates() -> None:
    with pytest.raises(ValueError, match="rate rows not found"):
        parse_tiotest_rates("tiotest failed")
    with pytest.raises(AssertionError, match="criteria failed"):
        check_tiobench_output(
            _SAMPLE_OUTPUT,
            _SAMPLE_OUTPUT,
            thresholds={"Write.Synchronous": ("gt", 500.0)},
        )


def test_tiobench_build_applies_patch_and_uses_gnu89(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_tiobench(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "tiotest"
    assert context.prepare_calls == [DATA_DIR]
    command, cwd = context.commands[0]
    assert cwd == source
    assert command.startswith("make ")
    assert "-std=gnu89" in command
    assert command.endswith(" tiotest")
