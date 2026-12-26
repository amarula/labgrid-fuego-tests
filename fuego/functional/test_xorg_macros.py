# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.xorg-macros test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_xorg_macros"
EXPECTED_CASES = ("test1", "test2")
_STATUS_PATTERN = r"^TEST-(\d+) (OK|FAIL)$"


def check_xorg_macros_output(output: str):
    """Parse and validate the Fuego xorg-macros test results."""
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
        raise AssertionError(f"xorg-macros test cases failed: {details}")
    return results


@pytest.fixture
def deployed_xorg_macros(fuego_deployer: Deployer) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.xorg-macros.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(
            DATA_DIR / "run-tests.sh",
            f"{remote_dir}/run-tests.sh",
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_xorg_macros(
    deployed_xorg_macros: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego xorg-macros build file checks on the DUT."""
    result = fuego_runner.run(
        "sh -v run-tests.sh",
        cwd=deployed_xorg_macros,
        timeout=60.0,
    )
    assert result.ok, f"xorg-macros run-tests.sh failed: {result.output}"
    results = check_xorg_macros_output(result.output)
    record_status_properties(record_property, results, prefix="xorg_macros")
