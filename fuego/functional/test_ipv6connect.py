# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.ipv6connect test."""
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


@dataclass(frozen=True)
class Ipv6ConnectBuild:
    """Host build artifacts for the ipv6connect test."""

    binary: Path
    source_dir: Path


def build_ipv6connect(
    context: BuildContext,
    package: PackageSpec,
) -> Ipv6ConnectBuild:
    """Build the ipv6connect binary."""
    build = build_make(context, package)
    return Ipv6ConnectBuild(binary=build.artifacts[0], source_dir=build.source_dir)


@pytest.fixture(scope="module")
def ipv6connect_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> Ipv6ConnectBuild:
    package = fuego_manifest["ipv6connect"]
    context = fuego_build_factory("ipv6connect", toolchain=fuego_toolchain)
    return build_ipv6connect(context, package)


@pytest.fixture(scope="module")
def deployed_ipv6connect(
    ipv6connect_build: Ipv6ConnectBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.ipv6connect.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/ipv6connect"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(ipv6connect_build.binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {shlex.quote(remote_binary)}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_ipv6connect(
    deployed_ipv6connect: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego ipv6connect loopback connect/accept test on the DUT."""
    result = fuego_runner.run(
        "./ipv6connect",
        cwd=deployed_ipv6connect,
        timeout=120.0,
    )
    assert result.ok, f"ipv6connect failed: {result.output}"
    record_property("ipv6connect_output_lines", len(result.output.splitlines()))
