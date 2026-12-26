# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.bonnie logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.benchmark.test_bonnie import (
    DATA_DIR,
    check_bonnie_output,
    parse_bonnie_output,
)
from fuego.helpers.manifest import PackageSpec


def _sample_csv() -> str:
    fields = ["1.98", "2.00a", "node", "1", "seed", "32M", "", "8000", "5"]
    for index in range(1, 7):
        fields.extend([str(index * 10), str(index)])
    fields.extend(["16", "", "", "", ""])
    for index in range(7, 13):
        fields.extend([str(index * 10), str(index)])
    fields.extend([f"{index}us" for index in range(1, 13)])
    return ",".join(fields) + "\n"


def _package() -> PackageSpec:
    return PackageSpec(
        name="bonnie",
        version="2.00a",
        url="https://example.org/bonnie++_2.00a.tar.gz",
        sha256="e" * 64,
        build_system="autotools",
        category="benchmark",
        fuego_name="Benchmark.bonnie",
        metadata={"artifacts": ["bonnie++"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.prepare_calls: list[Path | None] = []
        self.configure_calls: list[tuple[list[str], Path | None]] = []
        self.make_calls: list[tuple[list[str], Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "bonnie"
        self.prepare_calls.append(patch_root)
        return self.source_dir

    def configure(self, args=(), *, cwd=None, host=None, timeout=None) -> None:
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


def test_bonnie_parse_and_check_output() -> None:
    output = _sample_csv()
    metrics = parse_bonnie_output(output)
    assert metrics["Sequential_Output.PerChr.speed"] == 10.0
    assert metrics["Sequential_Output.PerChr.CPU"] == 1.0
    assert metrics["Random.Seeks.speed"] == 60.0
    assert metrics["Sequential_Create.Create.speed"] == 70.0
    assert metrics["Random_Create.Delete.CPU"] == 12.0
    assert check_bonnie_output(output) == metrics


def test_bonnie_check_rejects_missing_and_plus_values() -> None:
    with pytest.raises(ValueError, match="too few fields"):
        parse_bonnie_output("bonnie failed")
    fields = _sample_csv().strip().split(",")
    fields[8] = "+++++"
    fields[9] = "+++"
    plus_output = ",".join(fields) + "\n"
    metrics = parse_bonnie_output(plus_output)
    assert "Sequential_Output.PerChr.speed" not in metrics
    with pytest.raises(AssertionError, match="bonnie criteria failed"):
        check_bonnie_output(plus_output)


def test_bonnie_assets_present() -> None:
    assert (DATA_DIR / "criteria.json").is_file()


def test_bonnie_build_uses_autotools(tmp_path: Path) -> None:
    from fuego.benchmark.test_bonnie import build_bonnie

    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_bonnie(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "bonnie++"
    assert context.prepare_calls == [DATA_DIR]
    assert context.configure_calls == [([], source)]
    assert context.make_calls == [(["bonnie++"], source)]
