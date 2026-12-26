# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.sysvinit test."""
from __future__ import annotations

import os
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_sysvinit"
SCRIPT_NAME = 'sysvinit_test.sh'
EXPECTED_CASES = ('halt', 'last', 'mesg', 'shutdown', 'sulogin', 'utmpdump', 'wall')
REQUIRED_PROGRAMS = ('halt', 'last', 'mesg', 'runlevel', 'shutdown', 'sulogin', 'utmpdump', 'wall', 'expect')


def check_sysvinit_output(output: str):
    """Parse and validate the Fuego sysvinit command test results."""
    return check_suite_output(
        output,
        expected_cases=EXPECTED_CASES,
        test_name='sysvinit',
    )


@pytest.fixture
def sysvinit_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    return fuego_runner


@pytest.fixture
def deployed_sysvinit(
    sysvinit_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.sysvinit.{uuid.uuid4().hex}"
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


def test_sysvinit(
    deployed_sysvinit: str,
    sysvinit_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego sysvinit command tests on the DUT."""
    result = sysvinit_runner.run(
        f"sh {SCRIPT_NAME}",
        cwd=deployed_sysvinit,
        timeout=120.0,
    env={
        "test_passwd": os.environ.get("FUEGO_SYSVINIT_PASSWORD", ""),
    },
    )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_sysvinit_output(result.output)
    record_status_properties(record_property, results, prefix='sysvinit')
