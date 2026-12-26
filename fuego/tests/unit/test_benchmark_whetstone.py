# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.Whetstone logic."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from fuego.benchmark.test_whetstone import (
    DATA_DIR,
    SPECS,
    build_whetstone,
    check_whetstone_output,
    load_criteria,
    parse_whetstone_output,
    run_whetstone_with_scaling,
)
from fuego.helpers.build import BuildError
from fuego.helpers.criteria import evaluate_criteria
from fuego.helpers.manifest import PackageSpec

_PASSING_OUTPUT = """
Loops: 100000, Iterations: 1, Duration: 3 sec.
C Converted Double Precision Whetstones: 3333.3 MIPS
"""


def _package() -> PackageSpec:
    return PackageSpec(
        name="whetstone",
        version="1.2",
        url="https://example.org/whetstone.c",
        sha256="e" * 64,
        source_type="file",
        build_system="custom",
        category="benchmark",
        fuego_name="Benchmark.Whetstone",
        metadata={"source_file": "whetstone.c"},
    )


class _FakeBuildContext:
    def __init__(self, source_root: Path, workdir: Path) -> None:
        self.source_root = source_root
        self.workdir = workdir
        self.commands: list[tuple[str, Path | None]] = []

    def prepare(self, package: PackageSpec) -> Path:
        assert package.name == "whetstone"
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


def test_whetstone_spec_values_match_fuego() -> None:
    assert SPECS == {"default": 100_000}


def test_whetstone_parse_and_check_output() -> None:
    metrics = parse_whetstone_output(_PASSING_OUTPUT)
    assert metrics == {"Score": 3333.3}
    assert check_whetstone_output(_PASSING_OUTPUT) == metrics


def test_whetstone_criteria_document_and_evaluation() -> None:
    criteria = load_criteria()
    assert criteria == json.loads(
        (DATA_DIR / "criteria.json").read_text(encoding="utf-8")
    )
    result = evaluate_criteria(
        criteria,
        metrics={"default.Whetstone.Score": 3333.3},
        counts={"default.Whetstone": {"pass": 1, "fail": 0}},
    )
    assert result.passed
    assert result.checked == 2


def test_whetstone_check_rejects_insufficient_duration() -> None:
    output = "Insufficient duration- Increase the LOOP count\n"
    with pytest.raises(AssertionError, match="duration was too short"):
        check_whetstone_output(output)


def test_whetstone_check_rejects_missing_score() -> None:
    with pytest.raises(ValueError, match="score not found"):
        parse_whetstone_output("Whetstone failed to run")


def test_whetstone_check_rejects_low_score() -> None:
    with pytest.raises(AssertionError, match="criteria failed"):
        check_whetstone_output(_PASSING_OUTPUT.replace("3333.3", "0.5"))


class _FakeResult:
    def __init__(self, output: str) -> None:
        self.output = output


class _FakeRunner:
    def __init__(self, results: list[_FakeResult]) -> None:
        self.results = list(results)
        self.commands: list[tuple[str, str | None, float | None]] = []

    def run(
        self,
        command: str,
        *,
        cwd: str | None = None,
        timeout: float | None = None,
    ) -> _FakeResult:
        self.commands.append((command, cwd, timeout))
        return self.results.pop(0)


def test_whetstone_scales_loops_when_duration_is_insufficient() -> None:
    runner = _FakeRunner(
        [
            _FakeResult("Insufficient duration- Increase the LOOP count\n"),
            _FakeResult(_PASSING_OUTPUT),
        ]
    )
    result, executed_loops = run_whetstone_with_scaling(
        runner,
        "/tmp/remote",
        100_000,
    )
    assert result.output == _PASSING_OUTPUT
    assert executed_loops == 1_000_000
    assert [command for command, _, _ in runner.commands] == [
        "./whetstone 100000",
        "./whetstone 1000000",
    ]
    assert all(cwd == "/tmp/remote" for _, cwd, _ in runner.commands)


def test_whetstone_scaling_fails_after_max_attempts() -> None:
    runner = _FakeRunner(
        [
            _FakeResult("Insufficient duration- Increase the LOOP count\n"),
            _FakeResult("Insufficient duration- Increase the LOOP count\n"),
        ]
    )
    with pytest.raises(AssertionError, match="remained too short"):
        run_whetstone_with_scaling(runner, "/tmp/remote", 100_000, max_attempts=2)


def test_whetstone_build_uses_sdk_compiler(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    source_dir.mkdir()
    (source_dir / "whetstone.c").write_text("/* test */", encoding="utf-8")
    context = _FakeBuildContext(source_dir, tmp_path / "work")

    build = build_whetstone(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "whetstone"
    assert build.source_dir == source_dir
    assert len(context.commands) == 1
    command, cwd = context.commands[0]
    assert cwd == source_dir
    assert "whetstone.c" in command
    assert "-DTIME" in command
    assert "-lm" in command
    assert "-o whetstone" in command
    assert "CROSS_COMPILE" in command


def test_whetstone_build_rejects_missing_source(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    source_dir.mkdir()
    context = _FakeBuildContext(source_dir, tmp_path / "work")
    with pytest.raises(BuildError, match="source file not found"):
        build_whetstone(context, _package())
