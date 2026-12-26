# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.Dhrystone test."""
from __future__ import annotations

import json
import re
import shlex
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.build import BuildContext, BuildError
from fuego.helpers.criteria import evaluate_criteria
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.parser import MetricRule, first_metrics
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_dhrystone"
CRITERIA_PATH = DATA_DIR / "criteria.json"

SPECS = {
    "default": 10_000_000,
    "100M": 100_000_000,
    "500M": 500_000_000,
    "2000M": 2_000_000_000,
}

METRIC_RULES = (
    MetricRule(
        "microseconds_for_one_run",
        r"Microseconds for one run through Dhrystone:\s*([0-9]+(?:\.[0-9]+)?)",
    ),
    MetricRule(
        "Score",
        r"Dhrystones per Second:\s*([0-9]+(?:\.[0-9]+)?)",
    ),
)

_AUTO_SCALE_MESSAGE = "Measured time too small to obtain meaningful results"
_TRIED_RUNS_RE = re.compile(r"Trying\s+(\d+)\s+runs through Dhrystone:")
_COMPILER = "${CC:-${CROSS_COMPILE:?}gcc}"
_COMMON_FLAGS = (
    "-std=gnu89 -Wno-implicit-function-declaration -Wno-implicit-int "
    "-Wno-return-type"
)
_PASS1_COMMAND = (
    f"{_COMPILER} ${{CPPFLAGS:-}} ${{CFLAGS:-}} {_COMMON_FLAGS} "
    "-DTIME -c dry.c -o dry1.o"
)
_PASS2_COMMAND = (
    f"{_COMPILER} ${{CPPFLAGS:-}} ${{CFLAGS:-}} ${{LDFLAGS:-}} {_COMMON_FLAGS} "
    "-DPASS2 dry.c dry1.o -lm -o dhrystone"
)
_RUN_TIMEOUT = 900.0


def load_criteria(path: str | Path = CRITERIA_PATH) -> dict[str, Any]:
    """Load the migrated Fuego criteria document."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def parse_dhrystone_output(output: str) -> dict[str, float]:
    """Extract the final Dhrystone timing metrics from command output."""
    metrics = first_metrics(output, METRIC_RULES)
    missing = [
        name
        for name in ("microseconds_for_one_run", "Score")
        if name not in metrics
    ]
    if missing:
        raise ValueError(
            f"Dhrystone output is missing metrics {', '.join(missing)}:\n{output}"
        )
    return metrics


def parse_executed_loops(output: str) -> int | None:
    """Return the last loop count reported by Dhrystone, if present."""
    matches = list(_TRIED_RUNS_RE.finditer(output))
    if not matches:
        return None
    return int(matches[-1].group(1))


def check_dhrystone_output(
    output: str,
    criteria_document: dict[str, Any] | None = None,
) -> dict[str, float]:
    """Parse metrics and evaluate the Fuego criteria for a Dhrystone run."""
    metrics = parse_dhrystone_output(output)
    criteria = criteria_document if criteria_document is not None else load_criteria()
    criteria_result = evaluate_criteria(
        criteria,
        metrics={
            "default.Dhrystone.microseconds_for_one_run": metrics["microseconds_for_one_run"],
            "default.Dhrystone.Score": metrics["Score"],
        },
        counts={"default.Dhrystone": {"pass": 1, "fail": 0}},
    )
    if not criteria_result.passed:
        raise AssertionError(
            "Dhrystone criteria failed: " + "; ".join(criteria_result.failures)
        )
    return metrics


def build_dhrystone(context: BuildContext, package: PackageSpec) -> Path:
    """Cross-compile the pinned Dhrystone source and return the staged binary."""
    source_root = context.prepare(package)
    source_file = source_root / str(
        package.metadata.get("source_file", "v2.2/dry.c")
    )
    if not source_file.is_file():
        raise BuildError(f"Dhrystone source file not found: {source_file}")
    source_dir = source_file.parent
    context.run(_PASS1_COMMAND, cwd=source_dir)
    context.run(_PASS2_COMMAND, cwd=source_dir)
    staged = context.stage_files(
        ["dhrystone"],
        context.workdir / "stage",
        base_dir=source_dir,
    )
    return staged[0]


@pytest.fixture(scope="module")
def dhrystone_binary(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> Path:
    package = fuego_manifest["dhrystone"]
    context = fuego_build_factory("dhrystone", toolchain=fuego_toolchain)
    return build_dhrystone(context, package)


@pytest.fixture(scope="module")
def deployed_dhrystone(
    dhrystone_binary: Path,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Benchmark.Dhrystone.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/dhrystone"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(dhrystone_binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {shlex.quote(remote_binary)}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


@pytest.mark.parametrize(
    ("spec_name", "loops"),
    [
        pytest.param("default", SPECS["default"], id="default"),
        pytest.param("100M", SPECS["100M"], id="100M"),
        pytest.param("500M", SPECS["500M"], id="500M", marks=pytest.mark.slow),
        pytest.param("2000M", SPECS["2000M"], id="2000M", marks=pytest.mark.slow),
    ],
)
def test_dhrystone(
    spec_name: str,
    loops: int,
    deployed_dhrystone: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the selected Fuego Dhrystone spec on the DUT."""
    remote_dir = deployed_dhrystone
    result = fuego_runner.run(
        f"./dhrystone {loops}",
        cwd=remote_dir,
        timeout=_RUN_TIMEOUT,
    )
    assert result.ok, f"Dhrystone failed for spec {spec_name}: {result.output}"

    metrics = check_dhrystone_output(result.output)
    executed_loops = parse_executed_loops(result.output)
    auto_scaled = _AUTO_SCALE_MESSAGE in result.output

    record_property("dhrystone_spec", spec_name)
    record_property("dhrystone_requested_loops", loops)
    if executed_loops is not None:
        record_property("dhrystone_executed_loops", executed_loops)
    record_property("dhrystone_auto_scaled", auto_scaled)
    record_property("Dhrystone.Score", metrics["Score"])
    record_property(
        "Dhrystone.microseconds_for_one_run",
        metrics["microseconds_for_one_run"],
    )

    if not auto_scaled:
        assert executed_loops in (None, loops)
