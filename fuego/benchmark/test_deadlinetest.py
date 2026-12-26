# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.deadlinetest test."""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.build import BuildContext
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.rt_tests import (
    RtTestBuild,
    build_rt_test,
    deploy_rt_test,
    evaluate_thresholds,
    load_reference_thresholds,
    parse_interval_metrics,
    rt_scheduling_context,
)
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_deadlinetest"
REFERENCE_LOG = DATA_DIR / "reference.log"
SPECS = {
    "default": "-t 4",
}
_MAX_PATTERN = r"max_time:\s+(\d+)us"
_MIN_PATTERN = r"min_time:\s+(\d+)us"
_AVG_PATTERN = r"avg_time:\s+(\d+)us"


def check_deadlinetest_output(
    output: str,
    *,
    reference_path: str | Path = REFERENCE_LOG,
) -> dict[str, float]:
    """Parse deadline_test intervals and validate the migrated criteria."""
    metrics = parse_interval_metrics(
        output,
        max_pattern=_MAX_PATTERN,
        min_pattern=_MIN_PATTERN,
        avg_pattern=_AVG_PATTERN,
    )
    thresholds = load_reference_thresholds(reference_path)
    evaluate_thresholds(
        metrics,
        thresholds,
        namespace="default.intervals",
    )
    return metrics


def build_deadlinetest(
    context: BuildContext,
    package: PackageSpec,
) -> RtTestBuild:
    """Cross-compile deadline_test and return the staged binary."""
    return build_rt_test(context, package, target="deadline_test")


@pytest.fixture(scope="module")
def deadlinetest_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> RtTestBuild:
    package = fuego_manifest["deadlinetest"]
    context = fuego_build_factory("deadlinetest", toolchain=fuego_toolchain)
    return build_deadlinetest(context, package)


@pytest.fixture(scope="module")
def deployed_deadlinetest(
    deadlinetest_build: RtTestBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    with deploy_rt_test(
        deadlinetest_build.binary,
        fuego_deployer,
        fuego_runner,
        fuego_name="Benchmark.deadlinetest",
        binary_name="deadline_test",
    ) as remote_dir:
        yield remote_dir


@pytest.mark.parametrize(
    ("spec_name", "params"),
    list(SPECS.items()),
    ids=list(SPECS),
)
def test_deadlinetest(
    spec_name: str,
    params: str,
    deployed_deadlinetest: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the selected Fuego deadline_test spec on the DUT."""
    with rt_scheduling_context(fuego_runner):
        result = fuego_runner.run(
            f"./deadline_test {params}",
            cwd=deployed_deadlinetest,
            timeout=180.0,
        )
    assert result.ok, f"deadline_test failed for spec {spec_name}: {result.output}"
    metrics = check_deadlinetest_output(result.output)
    record_property("deadlinetest_spec", spec_name)
    for name, value in metrics.items():
        record_property(f"deadlinetest_{name}", value)
