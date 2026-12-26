# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.ltrace test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_ltrace"
EXPECTED_CASES = ("count", "help", "output", "syscall", "time")
_STATUS_PATTERN = r"^ -> (.*): TEST-(.*)$"


def check_ltrace_output(output: str):
    """Parse and validate the Fuego ltrace command test results."""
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
        raise AssertionError(f"ltrace test cases failed: {details}")
    return results


@pytest.fixture
def ltrace_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    if not fuego_runner.run("command -v ltrace").ok:
        pytest.skip("ltrace is not installed on the DUT")
    return fuego_runner


@pytest.fixture
def deployed_ltrace(
    ltrace_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.ltrace.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(
            DATA_DIR / "ltrace_test.sh",
            f"{remote_dir}/ltrace_test.sh",
        )
        fuego_deployer.put_directory(
            DATA_DIR / "tests",
            f"{remote_dir}/tests",
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_ltrace(
    deployed_ltrace: str,
    ltrace_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego ltrace command tests on the DUT."""
    result = ltrace_runner.run(
        "sh ltrace_test.sh",
        cwd=deployed_ltrace,
        timeout=120.0,
    )
    assert result.ok, f"ltrace_test.sh failed: {result.output}"
    results = check_ltrace_output(result.output)
    record_status_properties(record_property, results, prefix="ltrace")
