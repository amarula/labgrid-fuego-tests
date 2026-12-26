# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.pi_tests test."""
from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

import pytest

from fuego.helpers.build import BuildContext
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.rt_tests import (
    RtTestBuild,
    build_rt_test,
    deploy_rt_test,
    rt_scheduling_context,
)
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

SPECS = {
    "default": "--duration=60",
}
_ERROR_RE = re.compile(r"^ERROR:.*", re.MULTILINE)
_TOTAL_RE = re.compile(
    r"^Total inversion performed:\s*([0-9]+)",
    re.MULTILINE,
)


def check_pi_tests_output(output: str) -> int:
    """Validate the migrated Fuego pi_stress pass/fail criteria."""
    errors = _ERROR_RE.findall(output)
    if errors:
        raise AssertionError(
            "pi_stress reported errors: " + "; ".join(errors)
        )
    if "is deadlocked!" in output:
        raise AssertionError("pi_stress reported a deadlock")
    match = _TOTAL_RE.search(output)
    if match is None:
        raise AssertionError(
            "pi_stress did not report total inversions performed"
        )
    return int(match.group(1))


def build_pi_tests(
    context: BuildContext,
    package: PackageSpec,
) -> RtTestBuild:
    """Cross-compile pi_stress and return the staged binary."""
    return build_rt_test(context, package, target="pi_stress")


@pytest.fixture(scope="module")
def pi_tests_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> RtTestBuild:
    package = fuego_manifest["functional_pi_tests"]
    context = fuego_build_factory("functional_pi_tests", toolchain=fuego_toolchain)
    return build_pi_tests(context, package)


@pytest.fixture(scope="module")
def deployed_pi_tests(
    pi_tests_build: RtTestBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    with deploy_rt_test(
        pi_tests_build.binary,
        fuego_deployer,
        fuego_runner,
        fuego_name="Functional.pi_tests",
        binary_name="pi_stress",
    ) as remote_dir:
        yield remote_dir


@pytest.mark.parametrize(
    ("spec_name", "params"),
    list(SPECS.items()),
    ids=list(SPECS),
)
def test_pi_tests(
    spec_name: str,
    params: str,
    deployed_pi_tests: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the selected Fuego pi_stress spec on the DUT."""
    with rt_scheduling_context(fuego_runner):
        result = fuego_runner.run(
            f"./pi_stress {params}",
            cwd=deployed_pi_tests,
            timeout=180.0,
        )
    assert result.ok, f"pi_stress failed for spec {spec_name}: {result.output}"
    inversions = check_pi_tests_output(result.output)
    record_property("pi_tests_spec", spec_name)
    record_property("pi_tests_total_inversions", inversions)
