# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.file test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_file"
EXPECTED_CASES = ("help", "detect_bash_file_type")
_STATUS_PATTERN = r"^ -> (.*): TEST-(.*)$"


def check_file_output(output: str):
    """Parse and validate the Fuego file command test results."""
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
        raise AssertionError(f"file test cases failed: {details}")
    return results


@pytest.fixture
def file_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    if not fuego_runner.run("command -v file").ok:
        pytest.skip("file is not installed on the DUT")
    return fuego_runner


@pytest.fixture
def deployed_file(
    file_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.file.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(
            DATA_DIR / "file_test.sh",
            f"{remote_dir}/file_test.sh",
        )
        fuego_deployer.put_directory(
            DATA_DIR / "tests",
            f"{remote_dir}/tests",
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_file(
    deployed_file: str,
    file_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego file command tests on the DUT."""
    result = file_runner.run(
        "sh file_test.sh",
        cwd=deployed_file,
        timeout=60.0,
    )
    assert result.ok, f"file_test.sh failed: {result.output}"
    results = check_file_output(result.output)
    record_status_properties(record_property, results, prefix="file")
