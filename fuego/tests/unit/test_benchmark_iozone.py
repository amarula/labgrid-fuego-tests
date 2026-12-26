# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.IOzone logic."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from fuego.benchmark.test_iozone import (
    DATA_DIR,
    build_iozone,
    check_iozone_output,
    iozone_make_target,
    load_criteria,
    parse_iozone_output,
)
from fuego.helpers.manifest import PackageSpec

_SAMPLE_OUTPUT = """
Excel output is below:

"Writer report"
        "4"  "8"  "16"  "32"  "64"  "128"  "256"  "512"  "1024"  "2048"
"2048"   18838  11144  13120  3701  3145  2463  531  239  187  90

"Re-writer report"
        "4"  "8"  "16"  "32"  "64"  "128"  "256"  "512"  "1024"  "2048"
"2048"   57728  52339  45583  14922  21332  6107  1899  936  1063  368

"Reader report"
        "4"  "8"  "16"  "32"  "64"  "128"  "256"  "512"  "1024"  "2048"
"2048"   88381  109825  43171  32538  19814  7571  3974  1985  1883  717

"Re-Reader report"
        "4"  "8"  "16"  "32"  "64"  "128"  "256"  "512"  "1024"  "2048"
"2048"   75605  67907  36802  28777  15443  7604  3431  1955  2038  881

"Random read report"
        "4"  "8"  "16"  "32"  "64"  "128"  "256"  "512"  "1024"  "2048"
"2048"   112824  79549  43805  35224  20382  9791  3341  2142  2120  869

"Random write report"
        "4"  "8"  "16"  "32"  "64"  "128"  "256"  "512"  "1024"  "2048"
"2048"   73111  44583  42779  23356  11948  5481  1864  1474  1421  558

"Fwrite report"
        "4"  "8"  "16"  "32"  "64"  "128"  "256"  "512"  "1024"  "2048"
"2048"   100585  44722  23867  12485  24444  5273  2856  1009  1794  646

"Re-Fwrite report"
        "4"  "8"  "16"  "32"  "64"  "128"  "256"  "512"  "1024"  "2048"
"2048"   76396  60835  35825  21384  25931  5819  1881  2930  2344  586

"Fread report"
        "4"  "8"  "16"  "32"  "64"  "128"  "256"  "512"  "1024"  "2048"
"2048"   126294  244933  44089  23348  37078  8368  3898  2004  1978  915

"Re-Fread report"
        "4"  "8"  "16"  "32"  "64"  "128"  "256"  "512"  "1024"  "2048"
"2048"   134944  261263  48319  26567  39454  9440  4477  2249  2034  940
"""


def _package() -> PackageSpec:
    return PackageSpec(
        name="iozone",
        version="3.511",
        url="https://example.org/iozone3_511.tgz",
        sha256="2" * 64,
        build_system="custom",
        category="benchmark",
        fuego_name="Benchmark.IOzone",
        metadata={"artifacts": ["src/current/fileop", "src/current/iozone", "src/current/pit_server"]},
    )


class _FakeToolchain:
    def __init__(self, arch: str) -> None:
        self.arch = arch

    def get(self, key: str, default: str | None = None) -> str | None:
        if key == "ARCH":
            return self.arch
        return default

    def dump_machine(self) -> str:
        return "aarch64-voyager-linux"


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path, arch: str = "arm64") -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.toolchain = _FakeToolchain(arch)
        self.commands: list[tuple[str, Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "iozone"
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


def test_iozone_parse_and_check_output() -> None:
    metrics = parse_iozone_output(_SAMPLE_OUTPUT)
    assert metrics["2048_Kb_Record_Write.Write.Score"] == 90.0
    assert metrics["2048_Kb_Record_Write.ReWrite.Score"] == 368.0
    assert metrics["2048_Kb_Record_Read.Read.Score"] == 717.0
    assert metrics["2048_Kb_Record_Read.ReRead.Score"] == 881.0
    assert metrics["2048_Kb_Record_Read.Random_read.Score"] == 869.0
    assert metrics["2048_Kb_Record_Write.Random_write.Score"] == 558.0
    assert metrics["2048_Kb_Record_Write.Fwrite.Score"] == 646.0
    assert metrics["2048_Kb_Record_Write.ReFwrite.Score"] == 586.0
    assert metrics["2048_Kb_Record_Read.Fread.Score"] == 915.0
    assert metrics["2048_Kb_Record_Read.ReFread.Score"] == 940.0
    assert check_iozone_output(_SAMPLE_OUTPUT) == metrics


def test_iozone_check_rejects_missing_and_failed_criteria() -> None:
    with pytest.raises(ValueError, match="IOzone metrics missing"):
        parse_iozone_output("iozone failed")
    with pytest.raises(AssertionError, match="IOzone criteria failed"):
        check_iozone_output(
            _SAMPLE_OUTPUT,
            criteria={
                "criteria": [
                    {
                        "tguid": "2048_Kb_Record_Write.Write.Score",
                        "reference": {"operator": "gt", "value": 100000},
                    }
                ]
            },
        )


def test_iozone_criteria_asset_present() -> None:
    criteria = load_criteria()
    assert criteria == json.loads(
        (DATA_DIR / "criteria.json").read_text(encoding="utf-8")
    )
    assert len(criteria["criteria"]) == 10


def test_iozone_make_target_selects_architecture() -> None:
    assert iozone_make_target(_FakeToolchain("arm64")) == "linux-aarch64"
    assert iozone_make_target(_FakeToolchain("arm")) == "linux-arm"
    assert iozone_make_target(_FakeToolchain("x86_64")) == "linux-AMD64"
    with pytest.raises(ValueError, match="Unsupported IOzone architecture"):
        iozone_make_target(_FakeToolchain("riscv64"))


def test_iozone_build_uses_aarch64_target(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_iozone(context, _package())

    assert set(build.binaries) == {"fileop", "iozone", "pit_server"}
    assert build.binaries["iozone"] == tmp_path / "work" / "stage" / "iozone"
    command, cwd = context.commands[0]
    assert cwd == source
    assert command.startswith("cd src/current && make linux-aarch64 ")
    assert 'CC="$CC"' in command
    assert 'AR="$AR"' in command
