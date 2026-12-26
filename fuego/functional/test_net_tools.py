# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.net-tools test."""
from __future__ import annotations

import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.deploy import Deployer
from fuego.helpers.results import (
    parse_status_results,
    record_status_properties,
    validate_expected_cases,
)
from fuego.helpers.run import RemoteRunner

pytestmark = [pytest.mark.fuego, pytest.mark.functional]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_net_tools"
SCRIPT_NAME = "run-tests.sh"
EXPECTED_CASES = tuple(f"test{index}" for index in range(1, 8))
REQUIRED_PROGRAMS = ("arp", "hostname", "ifconfig", "ipmaddr", "iptunnel", "netstat", "route")
_STATUS_PATTERN = r"^TEST-(\d+) (OK|FAIL)$"


def check_net_tools_output(output: str):
    """Parse and validate the Fuego net-tools command test results."""
    results = parse_status_results(
        output,
        pattern=_STATUS_PATTERN,
        case_prefix="test",
        ok_token="OK",
    )
    validate_expected_cases(results, EXPECTED_CASES)
    if results.failing_cases:
        details = ", ".join(
            f"{name}={status}"
            for name, status in results.failing_cases.items()
        )
        raise AssertionError(f"net-tools test cases failed: {details}")
    return results


@pytest.fixture
def deployed_net_tools(
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.net-tools.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(
            DATA_DIR / SCRIPT_NAME,
            f"{remote_dir}/{SCRIPT_NAME}",
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_net_tools(
    deployed_net_tools: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego net-tools command checks on the DUT."""
    result = fuego_runner.run(
        f"sh {SCRIPT_NAME}",
        cwd=deployed_net_tools,
        timeout=60.0,
    )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_net_tools_output(result.output)
    record_status_properties(record_property, results, prefix="net_tools")
