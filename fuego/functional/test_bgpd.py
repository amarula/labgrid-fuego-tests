# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.bgpd test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_bgpd"
SCRIPT_NAME = "bgpd_test.sh"
EXPECTED_CASES = ("logfile", "pidfile", "ps", "syslog")
REQUIRED_PROGRAMS = ("bgpd", "zebra")


def check_bgpd_output(output: str):
    """Parse and validate the Fuego bgpd service test results."""
    return check_suite_output(
        output,
        expected_cases=EXPECTED_CASES,
        test_name="bgpd",
    )


def _sed_escape(value: str, delimiter: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("&", "\\&")
        .replace(delimiter, f"\\{delimiter}")
    )


def configure_bgpd(runner: RemoteRunner, remote_dir: str) -> None:
    """Apply board-specific interface and router values to bgpd configs."""
    ifeth = _sed_escape(os.environ.get("FUEGO_BGPD_IFETH", "eth0"), "/")
    router = _sed_escape(
        os.environ.get("FUEGO_BGPD_ROUTER", "192.168.246.0"),
        "|",
    )
    router_id = _sed_escape(
        os.environ.get("FUEGO_BGPD_ROUTER_ID", "192.168.0.15"),
        "/",
    )
    runner.run_check(
        f"sed -i 's/!interface xxx/interface {ifeth}/' data/zebra.conf && "
        f"sed -i 's|ip route xxx/24 xxx reject|"
        f"ip route {router}/24 {ifeth} reject|' data/zebra.conf && "
        f"sed -i 's/bgp router-id xxx/bgp router-id {router_id}/' "
        "data/bgpd.conf",
        cwd=remote_dir,
    )


@pytest.fixture
def bgpd_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    return fuego_runner


@pytest.fixture
def deployed_bgpd(
    bgpd_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.bgpd.{uuid.uuid4().hex}"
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


def test_bgpd(
    deployed_bgpd: str,
    bgpd_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego bgpd command tests on the DUT."""
    configure_bgpd(bgpd_runner, deployed_bgpd)
    result = bgpd_runner.run(
        f"sh {SCRIPT_NAME}",
        cwd=deployed_bgpd,
        timeout=120.0,
    )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_bgpd_output(result.output)
    record_status_properties(record_property, results, prefix="bgpd")
