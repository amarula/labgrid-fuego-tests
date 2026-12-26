# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.iperf3_server test."""
from __future__ import annotations

import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.deploy import Deployer
from fuego.helpers.fuego_suite import (
    check_suite_output,
    deploy_command_suite,
    require_programs,
)
from fuego.helpers.results import record_status_properties
from fuego.helpers.run import RemoteRunner

pytestmark = [pytest.mark.fuego, pytest.mark.functional]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_iperf3_server"
SCRIPT_NAME = "iperf3_server_test.sh"
EXPECTED_CASES = (
    "help",
    "client_port",
    "client",
    "client_UDP",
    "TCP port",
    "TCP",
    "UDP",
    "version",
)
REQUIRED_PROGRAMS = ("iperf3", "netstat", "killall")


def check_iperf3_server_output(output: str):
    """Parse and validate the Fuego iperf3 server test results."""
    return check_suite_output(
        output,
        expected_cases=EXPECTED_CASES,
        test_name="iperf3_server",
    )


@pytest.fixture
def iperf3_server_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    return fuego_runner


@pytest.fixture
def deployed_iperf3_server(
    iperf3_server_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.iperf3_server.{uuid.uuid4().hex}"
    deploy_command_suite(
        fuego_deployer,
        DATA_DIR,
        remote_dir,
        script_name=SCRIPT_NAME,
        directories=("tests",),
    )
    try:
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_iperf3_server(
    deployed_iperf3_server: str,
    iperf3_server_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego localhost iperf3 server command tests on the DUT."""
    try:
        result = iperf3_server_runner.run(
            f"sh {SCRIPT_NAME}",
            cwd=deployed_iperf3_server,
            timeout=150.0,
        )
    finally:
        iperf3_server_runner.run(
            "killall -KILL iperf3 >/dev/null 2>&1 || true"
        )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_iperf3_server_output(result.output)
    record_status_properties(record_property, results, prefix="iperf3_server")
