# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.ospf6d test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_ospf6d"
SCRIPT_NAME = "ospf6d_test.sh"
EXPECTED_CASES = ("logfile", "pidfile", "ps", "syslog")
REQUIRED_PROGRAMS = ("ospf6d", "zebra")


def check_ospf6d_output(output: str):
    """Parse and validate the Fuego ospf6d service test results."""
    return check_suite_output(
        output,
        expected_cases=EXPECTED_CASES,
        test_name="ospf6d",
    )


def _sed_escape(value: str, delimiter: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("&", "\\&")
        .replace(delimiter, f"\\{delimiter}")
    )


def configure_ospf6d(runner: RemoteRunner, remote_dir: str) -> None:
    """Apply the configured interface to the ospf6d zebra config."""
    ifeth = _sed_escape(
        os.environ.get("FUEGO_OSPF6D_IFETH", "eth0"),
        "/",
    )
    runner.run_check(
        f"sed -i 's/!interface xxx/interface {ifeth}/' data/zebra.conf",
        cwd=remote_dir,
    )


@pytest.fixture
def ospf6d_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    return fuego_runner


@pytest.fixture
def deployed_ospf6d(
    ospf6d_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.ospf6d.{uuid.uuid4().hex}"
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


def test_ospf6d(
    deployed_ospf6d: str,
    ospf6d_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego ospf6d command tests on the DUT."""
    configure_ospf6d(ospf6d_runner, deployed_ospf6d)
    result = ospf6d_runner.run(
        f"sh {SCRIPT_NAME}",
        cwd=deployed_ospf6d,
        timeout=120.0,
    )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_ospf6d_output(result.output)
    record_status_properties(record_property, results, prefix="ospf6d")
