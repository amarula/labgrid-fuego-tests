# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.vconfig test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_vconfig"
SCRIPT_NAME = 'vconfig_test.sh'
EXPECTED_CASES = ('add', 'addaddr', 'help', 'remove', 'set_flag', 'tag')
REQUIRED_PROGRAMS = ('vconfig', 'tcpdump', 'ping')


def check_vconfig_output(output: str):
    """Parse and validate the Fuego vconfig command test results."""
    return check_suite_output(
        output,
        expected_cases=EXPECTED_CASES,
        test_name='vconfig',
    )


@pytest.fixture
def vconfig_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    return fuego_runner


@pytest.fixture
def deployed_vconfig(
    vconfig_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.vconfig.{uuid.uuid4().hex}"
    deploy_command_suite(
        fuego_deployer,
        DATA_DIR,
        remote_dir,
        script_name=SCRIPT_NAME,
        directories=('tests',),
    )
    try:
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_vconfig(
    deployed_vconfig: str,
    vconfig_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego vconfig command tests on the DUT."""
    result = vconfig_runner.run(
        f"sh {SCRIPT_NAME}",
        cwd=deployed_vconfig,
        timeout=120.0,
    env={
        "vcon_ifeth": os.environ.get("FUEGO_VCONFIG_IFETH", "eth0"),
        "vcon_ip1": os.environ.get("FUEGO_VCONFIG_IP1", "192.168.255.1"),
        "vcon_ip2": os.environ.get("FUEGO_VCONFIG_IP2", "192.168.255.2"),
    },
    )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_vconfig_output(result.output)
    record_status_properties(record_property, results, prefix='vconfig')
