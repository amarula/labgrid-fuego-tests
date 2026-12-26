# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.rmaptest test."""
from __future__ import annotations

import shlex
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.build import BuildContext
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.recipes import build_make
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

SPECS = {
    "default": {
        "ITERATIONS": "100",
        "VMA": "100",
        "VMA_SIZE": "100",
        "TASKS": "100",
        "VMAS_FOR_PROCESS": "10",
    },
}


@dataclass(frozen=True)
class RmaptestBuild:
    """Host build artifacts for the rmaptest test."""

    binary: Path
    source_dir: Path


def rmaptest_command(spec: dict[str, str]) -> str:
    """Compose the Fuego rmap-test command line."""
    return (
        "./rmap-test -h "
        f"-i{spec['ITERATIONS']} "
        f"-n{spec['VMA']} "
        f"-s{spec['VMA_SIZE']} "
        f"-t{spec['TASKS']} "
        f"-V{spec['VMAS_FOR_PROCESS']} "
        "-v file1.dat"
    )


def build_rmaptest(context: BuildContext, package: PackageSpec) -> RmaptestBuild:
    """Cross-compile rmap-test and return the staged binary."""
    build = build_make(context, package)
    return RmaptestBuild(binary=build.artifacts[0], source_dir=build.source_dir)


@pytest.fixture(scope="module")
def rmaptest_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> RmaptestBuild:
    package = fuego_manifest["rmaptest"]
    context = fuego_build_factory("rmaptest", toolchain=fuego_toolchain)
    return build_rmaptest(context, package)


@pytest.fixture(scope="module")
def deployed_rmaptest(
    rmaptest_build: RmaptestBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.rmaptest.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/rmap-test"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(rmaptest_build.binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {shlex.quote(remote_binary)}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_rmaptest(
    deployed_rmaptest: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego rmap VM stress test on the DUT."""
    spec = SPECS["default"]
    result = fuego_runner.run(
        rmaptest_command(spec),
        cwd=deployed_rmaptest,
        timeout=180.0,
    )
    assert result.ok, f"rmap-test failed: {result.output}"
    record_property("rmaptest_iterations", spec["ITERATIONS"])
    record_property("rmaptest_tasks", spec["TASKS"])
