# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.perl-xml-simple test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_perl_xml_simple"
SCRIPT_NAME = "perl-xml-simple_test.sh"
EXPECTED_CASES = ("xml-simple-test01",)
REQUIRED_PROGRAMS = ("perl",)


def check_perl_xml_simple_output(output: str):
    """Parse and validate the Fuego perl-xml-simple test results."""
    return check_suite_output(
        output,
        expected_cases=EXPECTED_CASES,
        test_name="perl_xml_simple",
    )


@pytest.fixture
def perl_xml_simple_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    return fuego_runner


@pytest.fixture
def deployed_perl_xml_simple(
    perl_xml_simple_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.perl-xml-simple.{uuid.uuid4().hex}"
    deploy_command_suite(
        fuego_deployer,
        DATA_DIR,
        remote_dir,
        script_name=SCRIPT_NAME,
        directories=("tests", "data"),
    )
    try:
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_perl_xml_simple(
    deployed_perl_xml_simple: str,
    perl_xml_simple_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego Perl XML::Simple test on the DUT."""
    result = perl_xml_simple_runner.run(
        f"sh -v {SCRIPT_NAME}",
        cwd=deployed_perl_xml_simple,
        timeout=60.0,
    )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_perl_xml_simple_output(result.output)
    record_status_properties(record_property, results, prefix="perl_xml_simple")
