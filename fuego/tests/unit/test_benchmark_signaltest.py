# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.signaltest logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.benchmark.test_signaltest import (
    SPECS,
    check_signaltest_output,
)
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.rt_tests import (
    build_rt_test,
    load_reference_thresholds,
    parse_latency_metrics,
    rt_build_command,
    rt_scheduling_context,
)

_SAMPLE_OUTPUT = """
T: 0 ( 1234) P:60 C:  10000 Min:      1 Act:    2 Avg:      3 Max:      5
T: 1 ( 1235) P:60 C:  10000 Min:      2 Act:    3 Avg:      7 Max:      9
"""


def _package() -> PackageSpec:
    return PackageSpec(
        name="signaltest",
        version="2.11",
        url="https://example.org/rt-tests-2.11.tar.xz",
        sha256="d" * 64,
        build_system="custom",
        category="benchmark",
        fuego_name="Benchmark.signaltest",
        metadata={"artifacts": ["signaltest"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.commands: list[tuple[str, Path | None]] = []
        self.artifacts: list[list[str]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "signaltest"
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


def test_signaltest_specs_match_fuego() -> None:
    assert SPECS == {"default": "-t 2 -m -l 10000 -p 60 -q"}


def test_signaltest_parse_and_check_output() -> None:
    metrics = parse_latency_metrics(
        _SAMPLE_OUTPUT,
        pattern=r"^T:.*Min:\s+(\d+).*Avg:\s+(\d+) Max:\s+(\d+)",
    )
    assert metrics == {
        "max_latency": 9.0,
        "min_latency": 1.0,
        "avg_latency": 5.0,
    }
    assert check_signaltest_output(_SAMPLE_OUTPUT) == metrics
    thresholds = load_reference_thresholds(
        Path(__file__).resolve().parents[2]
        / "data"
        / "benchmark_signaltest"
        / "reference.log",
    )
    assert thresholds == {
        "max_latency": ("le", 1000.0),
        "min_latency": ("le", 1000.0),
        "avg_latency": ("le", 1000.0),
    }


def test_signaltest_check_rejects_missing_and_high_latency() -> None:
    with pytest.raises(ValueError, match="latency rows not found"):
        check_signaltest_output("signaltest failed")
    with pytest.raises(AssertionError, match="rt-tests criteria failed"):
        check_signaltest_output(
            "T: 0 ( 1234) P:60 C: 1 Min: 1 Act: 2 Avg: 3 Max: 1001\n"
        )


def test_rt_scheduling_context_restores_sysctl() -> None:
    calls: list[str] = []
    responses = iter(["950000", ""])

    class _Runner:
        def run(self, command: str, **_kwargs):
            calls.append(command)

            class _Result:
                ok = True
                stdout_text = next(responses, "")

            return _Result()

    with rt_scheduling_context(_Runner()):
        assert calls[-1] == "echo -1 > /proc/sys/kernel/sched_rt_runtime_us"
    assert calls[-1] == "echo 950000 > /proc/sys/kernel/sched_rt_runtime_us"


def test_signaltest_build_overrides_make_toolchain(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_rt_test(context, _package(), target="signaltest")

    assert build.binary == tmp_path / "work" / "stage" / "signaltest"
    command, cwd = context.commands[0]
    assert cwd == source
    assert command == rt_build_command("signaltest")
    assert "no_libcpupower=1" in command
    assert 'CC="${CC:-${CROSS_COMPILE:?}gcc}"' in command
    assert command.endswith(" signaltest")
    assert context.artifacts == [["signaltest"]]
