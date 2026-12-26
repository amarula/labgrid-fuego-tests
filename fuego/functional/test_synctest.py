# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.synctest test."""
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
from fuego.helpers.target import resolve_target_data_dir
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

SPECS = {
    "default": {
        "LEN": "30",
        "LOOP": "10",
    },
}


@dataclass(frozen=True)
class SynctestBuild:
    """Host build artifacts for the synctest test."""

    binary: Path
    source_dir: Path


def check_synctest_output(output: str) -> str:
    """Validate the migrated Fuego synctest processing check."""
    if "FAIL : sync not interrupted" in output:
        raise AssertionError(f"synctest reported sync not interrupted: {output}")
    if output.count("PASS : sync interrupted") != 1:
        raise AssertionError(
            f"expected one PASS marker in synctest output: {output}"
        )
    return "PASS : sync interrupted"


def build_synctest(context: BuildContext, package: PackageSpec) -> SynctestBuild:
    """Cross-compile synctest and return the staged binary."""
    build = build_make(context, package)
    return SynctestBuild(binary=build.artifacts[0], source_dir=build.source_dir)


@pytest.fixture(scope="module")
def synctest_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> SynctestBuild:
    package = fuego_manifest["synctest"]
    context = fuego_build_factory("synctest", toolchain=fuego_toolchain)
    return build_synctest(context, package)


@pytest.fixture(scope="module")
def deployed_synctest(
    synctest_build: SynctestBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    disk_root = resolve_target_data_dir(fuego_runner)
    remote_dir = f"{disk_root}/fuego.Functional.synctest.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/synctest"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(synctest_build.binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {shlex.quote(remote_binary)}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_synctest(
    deployed_synctest: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego sync interruption test on the DUT."""
    spec = SPECS["default"]
    result = fuego_runner.run(
        f"./synctest {spec['LEN']} {spec['LOOP']}",
        cwd=deployed_synctest,
        timeout=120.0,
    )
    assert result.ok, f"synctest failed: {result.output}"
    marker = check_synctest_output(result.output)
    record_property("synctest_len", spec["LEN"])
    record_property("synctest_loop", spec["LOOP"])
    record_property("synctest_result", marker)
