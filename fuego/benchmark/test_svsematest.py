# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.svsematest test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_svsematest"
REFERENCE_LOG = DATA_DIR / "reference.log"
SPECS = {
    "default": "-a -t -p99 -i100 -d25 -l10000",
}
_LATENCY_PATTERN = r".*, Min\s+(\d+).*, Avg\s+(\d+), Max\s+(\d+)"


def check_svsematest_output(
    output: str,
    *,
    reference_path: str | Path = REFERENCE_LOG,
) -> dict[str, float]:
    """Parse svsematest latencies and validate the migrated criteria."""
    return check_latency_output(
        output,
        pattern=_LATENCY_PATTERN,
        reference_path=reference_path,
    )


def build_svsematest(
    context: BuildContext,
    package: PackageSpec,
) -> RtTestBuild:
    """Cross-compile svsematest and return the staged binary."""
    return build_rt_test(context, package, target="svsematest")


@pytest.fixture(scope="module")
def svsematest_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> RtTestBuild:
    package = fuego_manifest["svsematest"]
    context = fuego_build_factory("svsematest", toolchain=fuego_toolchain)
    return build_svsematest(context, package)


@pytest.fixture(scope="module")
def deployed_svsematest(
    svsematest_build: RtTestBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    with deploy_rt_test(
        svsematest_build.binary,
        fuego_deployer,
        fuego_runner,
        fuego_name="Benchmark.svsematest",
        binary_name="svsematest",
    ) as remote_dir:
        yield remote_dir


@pytest.mark.parametrize(
    ("spec_name", "params"),
    list(SPECS.items()),
    ids=list(SPECS),
)
def test_svsematest(
    spec_name: str,
    params: str,
    deployed_svsematest: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the selected Fuego svsematest spec on the DUT."""
    with rt_scheduling_context(fuego_runner):
        result = fuego_runner.run(
            f"./svsematest {params} -q",
            cwd=deployed_svsematest,
            timeout=120.0,
        )
    assert result.ok, f"svsematest failed for spec {spec_name}: {result.output}"
    metrics = check_svsematest_output(result.output)
    record_property("svsematest_spec", spec_name)
    for name, value in metrics.items():
        record_property(f"svsematest_{name}", value)
