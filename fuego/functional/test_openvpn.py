# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.openvpn test."""
from __future__ import annotations

import os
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_openvpn"
SCRIPT_NAME = "openvpn_test.sh"
EXPECTED_CASES = (
    "genkey",
    "lport_client",
    "lport_server",
    "pid_client",
    "pid_server",
    "ps_client",
    "ps_server",
    "syslog-ng_client",
    "syslog-ng_server",
    "tun_client",
    "tun_server",
)
REQUIRED_PROGRAMS = ("openvpn", "netstat", "ifconfig")


def check_openvpn_output(output: str):
    """Parse and validate the Fuego openvpn service test results."""
    return check_suite_output(
        output,
        expected_cases=EXPECTED_CASES,
        test_name="openvpn",
    )


def configure_openvpn(runner: RemoteRunner, remote_dir: str) -> None:
    """Apply the configured server address to the openvpn client config."""
    srv_ip = os.environ.get("FUEGO_OPENVPN_SRV_IP", "127.0.0.1")
    runner.run_check(
        f"sed -i 's/remote_host/{srv_ip}/g' data/testcli.conf",
        cwd=remote_dir,
    )


@pytest.fixture
def openvpn_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    if not fuego_runner.run("test -c /dev/net/tun").ok:
        pytest.skip("/dev/net/tun is not available on the DUT")
    return fuego_runner


@pytest.fixture
def deployed_openvpn(
    openvpn_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.openvpn.{uuid.uuid4().hex}"
    deploy_command_suite(
        fuego_deployer,
        DATA_DIR,
        remote_dir,
        script_name=SCRIPT_NAME,
        board_lib=True,
        directories=("tests", "data"),
    )
    try:
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_openvpn(
    deployed_openvpn: str,
    openvpn_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego openvpn service tests on the DUT."""
    configure_openvpn(openvpn_runner, deployed_openvpn)
    result = openvpn_runner.run(
        f"sh {SCRIPT_NAME}",
        cwd=deployed_openvpn,
        timeout=300.0,
    )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_openvpn_output(result.output)
    record_status_properties(record_property, results, prefix="openvpn")
