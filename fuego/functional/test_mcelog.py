# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.mcelog test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_mcelog"
SCRIPT_NAME = 'mcelog_test.sh'
EXPECTED_CASES = ('mcelog_01', 'mcelog_02')
REQUIRED_PROGRAMS = ('mcelog',)


def check_mcelog_output(output: str):
    """Parse and validate the Fuego mcelog command test results."""
    return check_suite_output(
        output,
        expected_cases=EXPECTED_CASES,
        test_name='mcelog',
    )


@pytest.fixture
def mcelog_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    return fuego_runner


@pytest.fixture
def deployed_mcelog(
    mcelog_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.mcelog.{uuid.uuid4().hex}"
    deploy_command_suite(
        fuego_deployer,
        DATA_DIR,
        remote_dir,
        script_name=SCRIPT_NAME,
        directories=('tests',),
    )
    try:
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_mcelog(
    deployed_mcelog: str,
    mcelog_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego mcelog command tests on the DUT."""
    result = mcelog_runner.run(
        f"sh {SCRIPT_NAME}",
        cwd=deployed_mcelog,
        timeout=120.0,

    )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_mcelog_output(result.output)
    record_status_properties(record_property, results, prefix='mcelog')
