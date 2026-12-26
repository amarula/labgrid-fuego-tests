# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.netperf test."""
from __future__ import annotations

import shlex
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fuego.benchmark.test_netperf import NetperfBuild, build_netperf
from fuego.helpers.deploy import Deployer
from fuego.helpers.host_peer import discover_host_ip, peer_server
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_netperf"
SCRIPT_NAME = "netperf-random_rr_script"
COUNT = "50"
ITERATIONS = "5"


def netperf_rr_command(
    host_ip: str,
    count: str = COUNT,
    iterations: str = ITERATIONS,
) -> str:
    """Compose the Fuego random request/response netperf command."""
    return (
        f"sh {SCRIPT_NAME} {shlex.quote(host_ip)} "
        f"{count} {iterations}"
    )


def check_netperf_rr_output(
    output: str,
    *,
    iterations: int = 5,
) -> int:
    """Validate the Fuego random request/response iteration markers."""
    missing = [
        value
        for value in range(iterations, 0, -1)
        if f"=== {value} iterations left ===" not in output
    ]
    if missing:
        raise AssertionError(
            f"missing netperf iteration markers: {missing}\n{output}"
        )
    return iterations


@pytest.fixture(scope="module")
def functional_netperf_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> NetperfBuild:
    package = fuego_manifest["functional_netperf"]
    context = fuego_build_factory("functional_netperf", toolchain=fuego_toolchain)
    return build_netperf(context, package)


@pytest.fixture(scope="module")
def deployed_functional_netperf(
    functional_netperf_build: NetperfBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.netperf.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/netperf"
    remote_script = f"{remote_dir}/{SCRIPT_NAME}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(functional_netperf_build.binary, remote_binary)
        fuego_deployer.put_file(DATA_DIR / SCRIPT_NAME, remote_script)
        fuego_runner.run_check(
            f"chmod +x {remote_binary} {remote_script}"
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_functional_netperf(
    deployed_functional_netperf: str,
    functional_netperf_build: NetperfBuild,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego random UDP_RR netperf stress workload."""
    host_ip = discover_host_ip(fuego_runner)
    with peer_server(
        [str(functional_netperf_build.host_binary), "-D", "-4"],
        ip=host_ip,
        port=12865,
        wait_for_port=True,
    ) as peer:
        result = fuego_runner.run(
            netperf_rr_command(host_ip),
            cwd=deployed_functional_netperf,
            timeout=300.0,
        )
        peer_output = peer.read_output()
    assert result.ok, (
        f"netperf random_rr failed: {result.output}\npeer:\n{peer_output}"
    )
    iterations = check_netperf_rr_output(
        result.output,
        iterations=int(ITERATIONS),
    )
    record_property("functional_netperf_host_ip", host_ip)
    record_property("functional_netperf_count", COUNT)
    record_property("functional_netperf_iterations", iterations)
