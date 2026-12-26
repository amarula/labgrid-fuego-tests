# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.ethtool test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_ethtool"
EXPECTED_CASES = ("driver", "help", "show")
_STATUS_PATTERN = r"^ -> (.*): TEST-(.*)$"


def check_ethtool_output(output: str):
    """Parse and validate the Fuego ethtool test results."""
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
        raise AssertionError(f"ethtool test cases failed: {details}")
    return results


@pytest.fixture
def ethtool_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    if not fuego_runner.run("command -v ethtool").ok:
        pytest.skip("ethtool is not installed on the DUT")
    return fuego_runner


@pytest.fixture
def deployed_ethtool(
    ethtool_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.ethtool.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(
            DATA_DIR / "ethtool_test.sh",
            f"{remote_dir}/ethtool_test.sh",
        )
        fuego_deployer.put_file(
            DATA_DIR / "fuego_board_function_lib.sh",
            f"{remote_dir}/fuego_board_function_lib.sh",
        )
        fuego_deployer.put_directory(
            DATA_DIR / "tests",
            f"{remote_dir}/tests",
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_ethtool(
    deployed_ethtool: str,
    ethtool_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego ethtool help/info/show checks on the DUT."""
    result = ethtool_runner.run(
        "sh ethtool_test.sh",
        cwd=deployed_ethtool,
        timeout=60.0,
    )
    assert result.ok, f"ethtool_test.sh failed: {result.output}"
    results = check_ethtool_output(result.output)
    record_status_properties(record_property, results, prefix="ethtool")
