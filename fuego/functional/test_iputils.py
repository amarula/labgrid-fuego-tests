# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.iputils test."""
from __future__ import annotations

import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.deploy import Deployer
from fuego.helpers.fuego_suite import require_programs
from fuego.helpers.results import (
    parse_status_results,
    record_status_properties,
    validate_expected_cases,
)
from fuego.helpers.run import RemoteRunner

pytestmark = [pytest.mark.fuego, pytest.mark.functional]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_iputils"
SCRIPT_NAME = "run-tests.sh"
EXPECTED_CASES = tuple(f"test{index}" for index in range(1, 7))
REQUIRED_PROGRAMS = (
    "ifconfig",
    "route",
    "traceroute6",
    "clockdiff",
    "ping",
    "tracepath",
    "ping6",
    "tracepath6",
)
_STATUS_PATTERN = r"^TEST-(\d+) (OK|FAILED)$"


def check_iputils_output(output: str):
    """Parse and validate the Fuego iputils command test results."""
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
        raise AssertionError(f"iputils test cases failed: {details}")
    return results


@pytest.fixture
def iputils_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    return fuego_runner


@pytest.fixture
def deployed_iputils(
    iputils_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.iputils.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(
            DATA_DIR / SCRIPT_NAME,
            f"{remote_dir}/{SCRIPT_NAME}",
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_iputils(
    deployed_iputils: str,
    iputils_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego iputils command checks on the DUT."""
    result = iputils_runner.run(
        f"sh {SCRIPT_NAME}",
        cwd=deployed_iputils,
        timeout=180.0,
    )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_iputils_output(result.output)
    record_status_properties(record_property, results, prefix="iputils")
