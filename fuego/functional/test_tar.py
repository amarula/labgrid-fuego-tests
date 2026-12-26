# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.tar test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_tar"
EXPECTED_CASES = (
    "create01",
    "create02",
    "create03",
    "extract01",
    "extract02",
    "extract03",
    "help",
    "list01",
    "list02",
    "list03",
)
_STATUS_PATTERN = r"^ -> (.*): TEST-(.*)$"


def check_tar_output(output: str):
    """Parse and validate the Fuego Functional.tar test results."""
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
        raise AssertionError(f"tar test cases failed: {details}")
    return results


@pytest.fixture
def tar_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    if not fuego_runner.run("command -v tar").ok:
        pytest.skip("tar is not installed on the DUT")
    return fuego_runner


@pytest.fixture
def deployed_tar(
    tar_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.tar.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_directory(
            DATA_DIR / "tests",
            f"{remote_dir}/tests",
        )
        fuego_deployer.put_directory(
            DATA_DIR / "data",
            f"{remote_dir}/data",
        )
        fuego_deployer.put_file(
            DATA_DIR / "tar_test.sh",
            f"{remote_dir}/tar_test.sh",
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_tar(
    deployed_tar: str,
    tar_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego tar command test scripts on the DUT."""
    result = tar_runner.run(
        "sh ./tar_test.sh",
        cwd=deployed_tar,
        timeout=60.0,
    )
    assert result.ok, f"tar_test.sh failed: {result.output}"
    results = check_tar_output(result.output)
    record_status_properties(record_property, results, prefix="tar")
