# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.ospfd test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_ospfd"
SCRIPT_NAME = "ospfd_test.sh"
EXPECTED_CASES = ("logfile", "pidfile", "ps", "syslog")
REQUIRED_PROGRAMS = ("ospfd", "zebra")


def check_ospfd_output(output: str):
    """Parse and validate the Fuego ospfd service test results."""
    return check_suite_output(
        output,
        expected_cases=EXPECTED_CASES,
        test_name="ospfd",
    )


def _sed_escape(value: str, delimiter: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("&", "\\&")
        .replace(delimiter, f"\\{delimiter}")
    )


def configure_ospfd(runner: RemoteRunner, remote_dir: str) -> None:
    """Apply the configured interface to the ospfd zebra config."""
    ifeth = _sed_escape(
        os.environ.get("FUEGO_OSPFD_IFETH", "eth0"),
        "/",
    )
    runner.run_check(
        f"sed -i 's/!interface xxx/interface {ifeth}/' data/zebra.conf",
        cwd=remote_dir,
    )


@pytest.fixture
def ospfd_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    return fuego_runner


@pytest.fixture
def deployed_ospfd(
    ospfd_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.ospfd.{uuid.uuid4().hex}"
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


def test_ospfd(
    deployed_ospfd: str,
    ospfd_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego ospfd command tests on the DUT."""
    configure_ospfd(ospfd_runner, deployed_ospfd)
    result = ospfd_runner.run(
        f"sh {SCRIPT_NAME}",
        cwd=deployed_ospfd,
        timeout=120.0,
    )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_ospfd_output(result.output)
    record_status_properties(record_property, results, prefix="ospfd")
