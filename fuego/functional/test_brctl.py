# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.brctl test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_brctl"
EXPECTED_CASES = (
    "brctl->addbr",
    "brctl->delbr",
    "brctl->setageing",
    "brctl->sethello",
    "brctl->show",
    "brctl->showstp",
)
_STATUS_PATTERN = r"^ -> (.*): TEST-(.*)$"


def check_brctl_output(output: str):
    """Parse and validate the Fuego Functional.brctl test results."""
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
        raise AssertionError(f"brctl test cases failed: {details}")
    return results


@pytest.fixture
def brctl_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    if not fuego_runner.run("command -v brctl").ok:
        pytest.skip("brctl is not installed on the DUT")
    return fuego_runner


@pytest.fixture
def deployed_brctl(
    brctl_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.brctl.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_directory(
            DATA_DIR / "tests",
            f"{remote_dir}/tests",
        )
        fuego_deployer.put_file(
            DATA_DIR / "brctl_test.sh",
            f"{remote_dir}/brctl_test.sh",
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_brctl(
    deployed_brctl: str,
    brctl_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego brctl test scripts on the DUT."""
    result = brctl_runner.run(
        "sh ./brctl_test.sh",
        cwd=deployed_brctl,
        timeout=60.0,
    )
    assert result.ok, f"brctl_test.sh failed: {result.output}"
    results = check_brctl_output(result.output)
    record_status_properties(record_property, results, prefix="brctl")
