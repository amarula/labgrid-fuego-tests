# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.signaltest test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_signaltest"
REFERENCE_LOG = DATA_DIR / "reference.log"
SPECS = {
    "default": "-t 2 -m -l 10000 -p 60 -q",
}
_LATENCY_PATTERN = r"^T:.*Min:\s+(\d+).*Avg:\s+(\d+) Max:\s+(\d+)"


def check_signaltest_output(
    output: str,
    *,
    reference_path: str | Path = REFERENCE_LOG,
) -> dict[str, float]:
    """Parse signaltest latencies and validate the migrated Fuego criteria."""
    return check_latency_output(
        output,
        pattern=_LATENCY_PATTERN,
        reference_path=reference_path,
    )


def build_signaltest(
    context: BuildContext,
    package: PackageSpec,
) -> RtTestBuild:
    """Cross-compile signaltest and return the staged binary."""
    return build_rt_test(context, package, target="signaltest")


@pytest.fixture(scope="module")
def signaltest_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> RtTestBuild:
    package = fuego_manifest["signaltest"]
    context = fuego_build_factory("signaltest", toolchain=fuego_toolchain)
    return build_signaltest(context, package)


@pytest.fixture(scope="module")
def deployed_signaltest(
    signaltest_build: RtTestBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    with deploy_rt_test(
        signaltest_build.binary,
        fuego_deployer,
        fuego_runner,
        fuego_name="Benchmark.signaltest",
        binary_name="signaltest",
    ) as remote_dir:
        yield remote_dir


@pytest.mark.parametrize(
    ("spec_name", "params"),
    list(SPECS.items()),
    ids=list(SPECS),
)
def test_signaltest(
    spec_name: str,
    params: str,
    deployed_signaltest: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the selected Fuego signaltest spec on the DUT."""
    with rt_scheduling_context(fuego_runner):
        result = fuego_runner.run(
            f"./signaltest {params}",
            cwd=deployed_signaltest,
            timeout=120.0,
        )
    assert result.ok, f"signaltest failed for spec {spec_name}: {result.output}"
    metrics = check_signaltest_output(result.output)
    record_property("signaltest_spec", spec_name)
    for name, value in metrics.items():
        record_property(f"signaltest_{name}", value)
