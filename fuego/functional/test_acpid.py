# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.acpid test."""
from __future__ import annotations

import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.deploy import Deployer
from fuego.helpers.fuego_suite import (
    check_suite_output,
    deploy_command_suite,
    require_programs,
)
from fuego.helpers.results import record_status_properties
from fuego.helpers.run import RemoteRunner

pytestmark = [pytest.mark.fuego, pytest.mark.functional]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_acpid"
SCRIPT_NAME = "acpid_test.sh"
EXPECTED_CASES = ("help", "logfile", "ps", "reload", "socketfile")
REQUIRED_PROGRAMS = ("acpid",)


def check_acpid_output(output: str):
    """Parse and validate the Fuego acpid service test results."""
    return check_suite_output(
        output,
        expected_cases=EXPECTED_CASES,
        test_name="acpid",
    )


@pytest.fixture
def acpid_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    return fuego_runner


@pytest.fixture
def deployed_acpid(
    acpid_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.acpid.{uuid.uuid4().hex}"
    deploy_command_suite(
        fuego_deployer,
        DATA_DIR,
        remote_dir,
        script_name=SCRIPT_NAME,
        board_lib=True,
        directories=("tests", "data"),
    )
    try:
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_acpid(
    deployed_acpid: str,
    acpid_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego acpid command tests on the DUT."""
    result = acpid_runner.run(
        f"sh -v {SCRIPT_NAME}",
        cwd=deployed_acpid,
        timeout=120.0,
    )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_acpid_output(result.output)
    record_status_properties(record_property, results, prefix="acpid")
