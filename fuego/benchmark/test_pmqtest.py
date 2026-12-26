# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.pmqtest test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_pmqtest"
REFERENCE_LOG = DATA_DIR / "reference.log"
SPECS = {
    "default": "-Sp99 -i100 -d0 -l10000",
}
_LATENCY_PATTERN = r".*, Min\s+(\d+).*, Avg\s+(\d+), Max\s+(\d+)"


def check_pmqtest_output(
    output: str,
    *,
    reference_path: str | Path = REFERENCE_LOG,
) -> dict[str, float]:
    """Parse pmqtest latencies and validate the migrated criteria."""
    return check_latency_output(
        output,
        pattern=_LATENCY_PATTERN,
        reference_path=reference_path,
    )


def build_pmqtest(
    context: BuildContext,
    package: PackageSpec,
) -> RtTestBuild:
    """Cross-compile pmqtest and return the staged binary."""
    return build_rt_test(context, package, target="pmqtest")


@pytest.fixture(scope="module")
def pmqtest_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> RtTestBuild:
    package = fuego_manifest["pmqtest"]
    context = fuego_build_factory("pmqtest", toolchain=fuego_toolchain)
    return build_pmqtest(context, package)


@pytest.fixture(scope="module")
def deployed_pmqtest(
    pmqtest_build: RtTestBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    with deploy_rt_test(
        pmqtest_build.binary,
        fuego_deployer,
        fuego_runner,
        fuego_name="Benchmark.pmqtest",
        binary_name="pmqtest",
    ) as remote_dir:
        yield remote_dir


@pytest.mark.parametrize(
    ("spec_name", "params"),
    list(SPECS.items()),
    ids=list(SPECS),
)
def test_pmqtest(
    spec_name: str,
    params: str,
    deployed_pmqtest: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the selected Fuego pmqtest spec on the DUT."""
    with rt_scheduling_context(fuego_runner):
        result = fuego_runner.run(
            f"./pmqtest {params} -q",
            cwd=deployed_pmqtest,
            timeout=120.0,
        )
    assert result.ok, f"pmqtest failed for spec {spec_name}: {result.output}"
    metrics = check_pmqtest_output(result.output)
    record_property("pmqtest_spec", spec_name)
    for name, value in metrics.items():
        record_property(f"pmqtest_{name}", value)
