# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.iptables test."""
from __future__ import annotations

import shlex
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_iptables"
SCRIPT_NAME = "run-tests.sh"
EXPECTED_CASES = tuple(f"test{index}" for index in range(1, 10))
REQUIRED_PROGRAMS = ("iptables", "iptables-save", "iptables-restore")
_STATUS_PATTERN = r"^TEST-(\d+) (OK|FAIL)$"


def check_iptables_output(output: str):
    """Parse and validate the Fuego iptables command test results."""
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
        raise AssertionError(f"iptables test cases failed: {details}")
    return results


@pytest.fixture
def iptables_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    return fuego_runner


@pytest.fixture
def deployed_iptables(
    iptables_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.iptables.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(
            DATA_DIR / SCRIPT_NAME,
            f"{remote_dir}/{SCRIPT_NAME}",
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_iptables(
    deployed_iptables: str,
    iptables_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego iptables command tests on the DUT."""
    backup_path = f"{deployed_iptables}/rules.before"
    backup = iptables_runner.run(
        f"iptables-save > {shlex.quote(backup_path)}"
    )
    if not backup.ok:
        pytest.skip(
            "Unable to save iptables rules before the test: "
            f"{backup.output}"
        )
    try:
        result = iptables_runner.run(
            f"sh {SCRIPT_NAME}",
            cwd=deployed_iptables,
            timeout=60.0,
        )
    finally:
        restore = iptables_runner.run(
            f"iptables-restore < {shlex.quote(backup_path)}"
        )
    assert restore.ok, f"Failed to restore iptables rules: {restore.output}"
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_iptables_output(result.output)
    record_status_properties(record_property, results, prefix="iptables")
