# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.net-snmp test."""
from __future__ import annotations

import os
import re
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_net_snmp"
SCRIPT_NAME = "net-snmp_test.sh"
EXPECTED_CASES = (
    "snmpd_ps",
    "snmpdf",
    "snmpgetnext",
    "snmpget",
    "snmpset",
    "snmptranslate",
    "snmpwalk",
    "snmpd_syslog_ip",
    "snmpd_syslog",
    "snmptrapd_coldstart.sh",
    "snmptrapd_ps",
    "snmptrapd_syslog",
    "snmptrapd_warmstart",
)
REQUIRED_PROGRAMS = (
    "snmpget",
    "snmpgetnext",
    "snmpset",
    "snmpwalk",
    "snmptrap",
    "snmptranslate",
)
_IPADDR_ENV = "FUEGO_NET_SNMP_IPADDR"
_ROUTE_SRC_RE = re.compile(r"\bsrc\s+(\S+)")
_ADDR_INET_RE = re.compile(r"\binet\s+(\d+\.\d+\.\d+\.\d+)/")


def check_net_snmp_output(output: str):
    """Parse and validate the Fuego net-snmp service test results."""
    return check_suite_output(
        output,
        expected_cases=EXPECTED_CASES,
        test_name="net_snmp",
    )


def discover_target_ip(
    runner: RemoteRunner,
    *,
    env_var: str = _IPADDR_ENV,
) -> str:
    """Resolve the DUT IP address used by the net-snmp checks."""
    configured = os.environ.get(env_var)
    if configured:
        return configured
    route = runner.run("ip -4 route get 1.1.1.1")
    if route.ok:
        match = _ROUTE_SRC_RE.search(route.stdout_text)
        if match:
            return match.group(1)
    addresses = runner.run("ip -4 -o addr show scope global")
    if addresses.ok:
        match = _ADDR_INET_RE.search(addresses.stdout_text)
        if match:
            return match.group(1)
    return "127.0.0.1"


@pytest.fixture
def net_snmp_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    return fuego_runner


@pytest.fixture
def deployed_net_snmp(
    net_snmp_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.net-snmp.{uuid.uuid4().hex}"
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


def test_net_snmp(
    deployed_net_snmp: str,
    net_snmp_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego net-snmp service tests on the DUT."""
    remotehost = discover_target_ip(net_snmp_runner)
    result = net_snmp_runner.run(
        f"sh {SCRIPT_NAME}",
        cwd=deployed_net_snmp,
        env={"remotehost": remotehost},
        timeout=300.0,
    )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_net_snmp_output(result.output)
    record_property("net_snmp_remotehost", remotehost)
    record_status_properties(record_property, results, prefix="net_snmp")
