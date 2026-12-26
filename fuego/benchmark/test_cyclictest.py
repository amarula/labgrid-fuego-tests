# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.cyclictest test."""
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
    check_latency_output,
    deploy_rt_test,
    rt_scheduling_context,
)
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_cyclictest"
REFERENCE_LOG = DATA_DIR / "reference.log"
SPECS = {
    "default": "-S -p 60 -m -D 20 -i 1000 -q",
}
_LATENCY_PATTERN = r"^T:.*Min:\s+(\d+).*Avg:\s+(\d+) Max:\s+(\d+)"


def check_cyclictest_output(
    output: str,
    *,
    reference_path: str | Path = REFERENCE_LOG,
) -> dict[str, float]:
    """Parse cyclictest latencies and validate the migrated Fuego criteria."""
    return check_latency_output(
        output,
        pattern=_LATENCY_PATTERN,
        reference_path=reference_path,
    )


def build_cyclictest(
    context: BuildContext,
    package: PackageSpec,
) -> RtTestBuild:
    """Cross-compile cyclictest and return the staged binary."""
    return build_rt_test(context, package, target="cyclictest")


@pytest.fixture(scope="module")
def cyclictest_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> RtTestBuild:
    package = fuego_manifest["cyclictest"]
    context = fuego_build_factory("cyclictest", toolchain=fuego_toolchain)
    return build_cyclictest(context, package)


@pytest.fixture(scope="module")
def deployed_cyclictest(
    cyclictest_build: RtTestBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    with deploy_rt_test(
        cyclictest_build.binary,
        fuego_deployer,
        fuego_runner,
        fuego_name="Benchmark.cyclictest",
        binary_name="cyclictest",
    ) as remote_dir:
        yield remote_dir


@pytest.mark.parametrize(
    ("spec_name", "params"),
    list(SPECS.items()),
    ids=list(SPECS),
)
def test_cyclictest(
    spec_name: str,
    params: str,
    deployed_cyclictest: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the selected Fuego cyclictest spec on the DUT."""
    with rt_scheduling_context(fuego_runner):
        result = fuego_runner.run(
            f"./cyclictest {params}",
            cwd=deployed_cyclictest,
            timeout=120.0,
        )
    assert result.ok, f"cyclictest failed for spec {spec_name}: {result.output}"
    metrics = check_cyclictest_output(result.output)
    record_property("cyclictest_spec", spec_name)
    for name, value in metrics.items():
        record_property(f"cyclictest_{name}", value)
