# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.Dhrystone logic."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from fuego.benchmark.test_dhrystone import (
    DATA_DIR,
    SPECS,
    build_dhrystone,
    check_dhrystone_output,
    load_criteria,
    parse_dhrystone_output,
    parse_executed_loops,
)
from fuego.helpers.build import BuildError
from fuego.helpers.criteria import evaluate_criteria
from fuego.helpers.manifest import PackageSpec

_AUTO_SCALED_OUTPUT = """
Dhrystone Benchmark, Version C, Version 2.2
Program compiled without 'register' attribute
Using time(), HZ=1

Trying 1000000 runs through Dhrystone:
Measured time too small to obtain meaningful results

Trying 10000000 runs through Dhrystone:
Measured time too small to obtain meaningful results

Trying 100000000 runs through Dhrystone:
Microseconds for one run through Dhrystone:        0.1
Dhrystones per Second:                        20000000

"""

_DIRECT_OUTPUT = """
Dhrystone Benchmark, Version C, Version 2.2

Trying 10000000 runs through Dhrystone:
Microseconds for one run through Dhrystone:          1.2
Dhrystones per Second:                           833333

"""


def _package() -> PackageSpec:
    return PackageSpec(
        name="dhrystone",
        version="2.2",
        url="https://example.org/dhrystone.tar.gz",
        sha256="a" * 64,
        build_system="custom",
        category="benchmark",
        fuego_name="Benchmark.Dhrystone",
        metadata={"source_file": "v2.2/dry.c"},
    )


class _FakeBuildContext:
    def __init__(self, source_root: Path, workdir: Path) -> None:
        self.source_root = source_root
        self.workdir = workdir
        self.commands: list[tuple[str, Path | None]] = []

    def prepare(self, package: PackageSpec) -> Path:
        assert package.name == "dhrystone"
        return self.source_root

    def run(self, command: str, *, cwd: Path | None = None, **kwargs) -> None:
        self.commands.append((command, cwd))

    def stage_files(
        self,
        files: list[str],
        destination: Path,
        *,
        base_dir: Path | None = None,
    ) -> list[Path]:
        destination.mkdir(parents=True, exist_ok=True)
        staged = []
        for name in files:
            target = destination / name
            target.write_bytes(b"")
            staged.append(target)
        return staged


def test_dhrystone_spec_values_match_fuego() -> None:
    assert SPECS == {
        "default": 10_000_000,
        "100M": 100_000_000,
        "500M": 500_000_000,
        "2000M": 2_000_000_000,
    }


def test_dhrystone_parse_auto_scaled_output() -> None:
    metrics = parse_dhrystone_output(_AUTO_SCALED_OUTPUT)
    assert metrics == {
        "microseconds_for_one_run": 0.1,
        "Score": 20_000_000.0,
    }
    assert parse_executed_loops(_AUTO_SCALED_OUTPUT) == 100_000_000
    assert "Measured time too small to obtain meaningful results" in _AUTO_SCALED_OUTPUT


def test_dhrystone_parse_direct_output() -> None:
    metrics = parse_dhrystone_output(_DIRECT_OUTPUT)
    assert metrics == {
        "microseconds_for_one_run": 1.2,
        "Score": 833_333.0,
    }
    assert parse_executed_loops(_DIRECT_OUTPUT) == 10_000_000
    assert parse_executed_loops("no run count") is None


def test_dhrystone_parse_missing_metrics() -> None:
    with pytest.raises(ValueError, match="missing metrics"):
        parse_dhrystone_output("Dhrystone failed to run")


def test_dhrystone_criteria_document_and_evaluation() -> None:
    criteria = load_criteria()
    assert criteria == json.loads((DATA_DIR / "criteria.json").read_text(encoding="utf-8"))
    result = evaluate_criteria(
        criteria,
        metrics={
            "default.Dhrystone.Score": 20_000_000.0,
            "default.Dhrystone.microseconds_for_one_run": 0.1,
        },
        counts={"default.Dhrystone": {"pass": 1, "fail": 0}},
    )
    assert result.passed
    assert result.checked == 2


def test_dhrystone_check_output_evaluates_criteria() -> None:
    metrics = check_dhrystone_output(_DIRECT_OUTPUT)
    assert metrics["Score"] == 833_333.0

    zero_score = _DIRECT_OUTPUT.replace("833333", "0")
    with pytest.raises(AssertionError, match="criteria failed"):
        check_dhrystone_output(zero_score)


def test_dhrystone_build_uses_sdk_and_two_pass_recipe(tmp_path: Path) -> None:
    source_dir = tmp_path / "src" / "v2.2"
    source_dir.mkdir(parents=True)
    (source_dir / "dry.c").write_text("/* test */", encoding="utf-8")
    context = _FakeBuildContext(tmp_path / "src", tmp_path / "work")

    staged = build_dhrystone(context, _package())

    assert staged == tmp_path / "work" / "stage" / "dhrystone"
    assert len(context.commands) == 2
    pass1, cwd1 = context.commands[0]
    pass2, cwd2 = context.commands[1]
    assert cwd1 == source_dir
    assert cwd2 == source_dir
    assert "-DTIME" in pass1
    assert "-DPASS2" not in pass1
    assert "-DPASS2" in pass2
    assert "-lm" in pass2
    assert "-std=gnu89" in pass1
    assert "CROSS_COMPILE" in pass1


def test_dhrystone_build_rejects_missing_source(tmp_path: Path) -> None:
    source_root = tmp_path / "src"
    source_root.mkdir()
    context = _FakeBuildContext(source_root, tmp_path / "work")
    with pytest.raises(BuildError, match="source file not found"):
        build_dhrystone(context, _package())
