# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.initscripts test."""
from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.deploy import Deployer
from fuego.helpers.fuego_suite import deploy_command_suite, require_programs
from fuego.helpers.results import (
    StatusResults,
    record_status_properties,
    validate_expected_cases,
)
from fuego.helpers.run import RemoteRunner

pytestmark = [pytest.mark.fuego, pytest.mark.functional]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_initscripts"
SCRIPT_NAME = "initscripts_test.sh"
EXPECTED_CASES = ("halt", "ifdown_ifup", "sendsigs")
REQUIRED_PROGRAMS = ("ifup", "ifdown", "ifconfig")
_STATUS_RE = re.compile(r"^ -> (.*): TEST-(PASS|SKIP|FAIL)$", re.MULTILINE)


def parse_initscripts_output(output: str) -> StatusResults:
    """Parse Fuego initscripts statuses, preserving SKIP results."""
    cases: dict[str, str] = {}
    for match in _STATUS_RE.finditer(output):
        cases[match.group(1)] = match.group(2)
    return StatusResults(cases=cases)


def check_initscripts_output(output: str) -> StatusResults:
    """Validate the Fuego initscripts results."""
    results = parse_initscripts_output(output)
    validate_expected_cases(results, EXPECTED_CASES)
    failed = {
        name: status
        for name, status in results.cases.items()
        if status == "FAIL"
    }
    if failed:
        details = ", ".join(
            f"{name}={status}" for name, status in failed.items()
        )
        raise AssertionError(f"initscripts test cases failed: {details}")
    return results


@pytest.fixture
def initscripts_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    return fuego_runner


@pytest.fixture
def deployed_initscripts(
    initscripts_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.initscripts.{uuid.uuid4().hex}"
    deploy_command_suite(
        fuego_deployer,
        DATA_DIR,
        remote_dir,
        script_name=SCRIPT_NAME,
        directories=("tests",),
    )
    try:
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_initscripts(
    deployed_initscripts: str,
    initscripts_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego initscripts command tests on the DUT."""
    try:
        result = initscripts_runner.run(
            f"sh {SCRIPT_NAME}",
            cwd=deployed_initscripts,
            timeout=90.0,
        )
    finally:
        initscripts_runner.run(
            "ifup lo >/dev/null 2>&1 || "
            "ifconfig lo up >/dev/null 2>&1 || true"
        )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_initscripts_output(result.output)
    record_status_properties(record_property, results, prefix="initscripts")
