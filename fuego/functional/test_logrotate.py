# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.logrotate test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_logrotate"
EXPECTED_CASES = (
    "test config",
    "help",
    "log rotation",
    "log rotation size",
    "log status add",
)
_STATUS_PATTERN = r"^ -> (.*): TEST-(.*)$"


def check_logrotate_output(output: str):
    """Parse and validate the Fuego logrotate test results."""
    results = parse_status_results(
        output,
        pattern=_STATUS_PATTERN,
        case_prefix="",
        ok_token="PASS",
    )
    validate_expected_cases(results, EXPECTED_CASES)
    if results.failing_cases:
        details = ", ".join(
            f"{name}={status}"
            for name, status in results.failing_cases.items()
        )
        raise AssertionError(f"logrotate test cases failed: {details}")
    return results


@pytest.fixture
def logrotate_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    if not fuego_runner.run("command -v logrotate").ok:
        pytest.skip("logrotate is not installed on the DUT")
    if not fuego_runner.run("command -v date").ok:
        pytest.skip("date is not installed on the DUT")
    return fuego_runner


@pytest.fixture
def deployed_logrotate(
    logrotate_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.logrotate.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(
            DATA_DIR / "logrotate_test.sh",
            f"{remote_dir}/logrotate_test.sh",
        )
        fuego_deployer.put_directory(
            DATA_DIR / "tests",
            f"{remote_dir}/tests",
        )
        fuego_deployer.put_directory(
            DATA_DIR / "data",
            f"{remote_dir}/data",
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_logrotate(
    deployed_logrotate: str,
    logrotate_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego logrotate command tests on the DUT."""
    result = logrotate_runner.run(
        "sh logrotate_test.sh",
        cwd=deployed_logrotate,
        timeout=120.0,
    )
    assert result.ok, f"logrotate_test.sh failed: {result.output}"
    results = check_logrotate_output(result.output)
    record_status_properties(record_property, results, prefix="logrotate")
