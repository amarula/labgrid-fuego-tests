# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.libxml test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_libxml"
SCRIPT_NAME = 'libxml_test.sh'
EXPECTED_CASES = ('xmlcatalog2', 'xmlcatalog3', 'xmlcatalog1', 'xmllint1', 'xmllint3', 'xmllint4', 'xmllint2')
REQUIRED_PROGRAMS = ('xmlcatalog', 'xmllint')


def check_libxml_output(output: str):
    """Parse and validate the Fuego libxml command test results."""
    return check_suite_output(
        output,
        expected_cases=EXPECTED_CASES,
        test_name='libxml',
    )


@pytest.fixture
def libxml_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    return fuego_runner


@pytest.fixture
def deployed_libxml(
    libxml_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.libxml.{uuid.uuid4().hex}"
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


def test_libxml(
    deployed_libxml: str,
    libxml_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego libxml command tests on the DUT."""
    result = libxml_runner.run(
        f"sh {SCRIPT_NAME}",
        cwd=deployed_libxml,
        timeout=120.0,

    )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_libxml_output(result.output)
    record_status_properties(record_property, results, prefix='libxml')
