# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.trousers test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_trousers"
SCRIPT_NAME = "trousers_test.sh"
EXPECTED_CASES = ("help", "start")
REQUIRED_PROGRAMS = ("tcsd",)


def check_trousers_output(output: str):
    """Parse and validate the Fuego trousers service test results."""
    return check_suite_output(
        output,
        expected_cases=EXPECTED_CASES,
        test_name="trousers",
    )


@pytest.fixture
def trousers_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    return fuego_runner


@pytest.fixture
def deployed_trousers(
    trousers_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.trousers.{uuid.uuid4().hex}"
    deploy_command_suite(
        fuego_deployer,
        DATA_DIR,
        remote_dir,
        script_name=SCRIPT_NAME,
        board_lib=True,
        directories=("tests",),
    )
    try:
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_trousers(
    deployed_trousers: str,
    trousers_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego trousers command tests on the DUT."""
    result = trousers_runner.run(
        f"sh {SCRIPT_NAME}",
        cwd=deployed_trousers,
        timeout=60.0,
    )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_trousers_output(result.output)
    record_status_properties(record_property, results, prefix="trousers")
