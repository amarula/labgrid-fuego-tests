# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.ptsematest test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_ptsematest"
REFERENCE_LOG = DATA_DIR / "reference.log"
SPECS = {
    "default": "-a -t -p99 -i100 -d25 -l100000",
}
_LATENCY_PATTERN = r".*, Min\s+(\d+).*, Avg\s+(\d+), Max\s+(\d+)"


def check_ptsematest_output(
    output: str,
    *,
    reference_path: str | Path = REFERENCE_LOG,
) -> dict[str, float]:
    """Parse ptsematest latencies and validate the migrated criteria."""
    return check_latency_output(
        output,
        pattern=_LATENCY_PATTERN,
        reference_path=reference_path,
    )


def build_ptsematest(
    context: BuildContext,
    package: PackageSpec,
) -> RtTestBuild:
    """Cross-compile ptsematest and return the staged binary."""
    return build_rt_test(context, package, target="ptsematest")


@pytest.fixture(scope="module")
def ptsematest_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> RtTestBuild:
    package = fuego_manifest["ptsematest"]
    context = fuego_build_factory("ptsematest", toolchain=fuego_toolchain)
    return build_ptsematest(context, package)


@pytest.fixture(scope="module")
def deployed_ptsematest(
    ptsematest_build: RtTestBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    with deploy_rt_test(
        ptsematest_build.binary,
        fuego_deployer,
        fuego_runner,
        fuego_name="Benchmark.ptsematest",
        binary_name="ptsematest",
    ) as remote_dir:
        yield remote_dir


@pytest.mark.parametrize(
    ("spec_name", "params"),
    list(SPECS.items()),
    ids=list(SPECS),
)
def test_ptsematest(
    spec_name: str,
    params: str,
    deployed_ptsematest: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the selected Fuego ptsematest spec on the DUT."""
    with rt_scheduling_context(fuego_runner):
        result = fuego_runner.run(
            f"./ptsematest {params} -q",
            cwd=deployed_ptsematest,
            timeout=180.0,
        )
    assert result.ok, f"ptsematest failed for spec {spec_name}: {result.output}"
    metrics = check_ptsematest_output(result.output)
    record_property("ptsematest_spec", spec_name)
    for name, value in metrics.items():
        record_property(f"ptsematest_{name}", value)
