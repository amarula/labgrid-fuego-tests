# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.fio logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.benchmark.test_fio import (
    DATA_DIR,
    build_fio,
    check_fio_output,
    parse_fio_output,
)
from fuego.helpers.manifest import PackageSpec

_SAMPLE_OUTPUT = """
  READ: bw=100MiB/s (105MB/s), 100MiB/s-100MiB/s (105MB/s-105MB/s), io=3000MiB (3146MB), run=30001-30001msec
  READ: bw=200MiB/s (210MB/s), 200MiB/s-200MiB/s (210MB/s-210MB/s), io=3000MiB (3146MB), run=30001-30001msec
  WRITE: bw=300MiB/s (315MB/s), 300MiB/s-300MiB/s (315MB/s-315MB/s), io=3000MiB (3146MB), run=30001-30001msec
  WRITE: bw=400MiB/s (419MB/s), 400MiB/s-400MiB/s (419MB/s-419MB/s), io=3000MiB (3146MB), run=30001-30001msec
  READ: bw=50MiB/s (52MB/s), 50MiB/s-50MiB/s (52MB/s-52MB/s), io=10MiB (10MB), run=200msec
  WRITE: bw=60MiB/s (63MB/s), 60MiB/s-60MiB/s (63MB/s-63MB/s), io=10MiB (10MB), run=200msec
"""


def _package() -> PackageSpec:
    return PackageSpec(
        name="fio",
        version="3.43",
        url="https://example.org/fio-3.43.tar.gz",
        sha256="d" * 64,
        build_system="custom",
        category="benchmark",
        fuego_name="Benchmark.fio",
        metadata={"artifacts": ["fio"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.toolchain = None
        self.commands: list[tuple[list[str], Path | None]] = []
        self.make_calls: list[tuple[list[str], Path | None]] = []
        self.staged: list[list[str]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "fio"
        return self.source_dir

    def run(self, command, *, cwd=None, timeout=None, **kwargs) -> None:
        self.commands.append((list(command), cwd))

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


def test_fio_parse_and_check_output() -> None:
    metrics = parse_fio_output(_SAMPLE_OUTPUT)
    assert metrics["Read.Seq.speed"] == 105 * 1024.0
    assert metrics["Read.Random.speed"] == 210 * 1024.0
    assert metrics["Write.Seq.speed"] == 315 * 1024.0
    assert metrics["Write.Random.speed"] == 419 * 1024.0
    assert metrics["File.Read.speed"] == 52 * 1024.0
    assert metrics["File.Write.speed"] == 63 * 1024.0
    assert check_fio_output(_SAMPLE_OUTPUT) == metrics


def test_fio_check_rejects_missing_and_failed_criteria() -> None:
    with pytest.raises(ValueError, match="expected 6 fio"):
        parse_fio_output("fio failed")
    with pytest.raises(AssertionError, match="fio criteria failed"):
        check_fio_output(
            _SAMPLE_OUTPUT,
            criteria={
                "criteria": [
                    {
                        "tguid": "Read.Seq.speed",
                        "reference": {"operator": "gt", "value": 999999},
                    }
                ]
            },
        )


def test_fio_assets_present() -> None:
    assert (DATA_DIR / "ssd-test.fio").is_file()
    assert (DATA_DIR / "fsx.fio").is_file()
    assert (DATA_DIR / "criteria.json").is_file()


def test_fio_build_configures_and_makes(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_fio(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "fio"
    configure, cwd = context.commands[0]
    assert cwd == source
    assert configure[0] == "./configure"
    assert "--disable-native" in configure
    assert "--disable-numa" in configure
    assert context.make_calls == [([], source)]
