# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.atmtcp test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_atmtcp"
SCRIPT_NAME = "atmtcp_test.sh"
EXPECTED_CASES = ("help", "virtual")
REQUIRED_PROGRAMS = ("atmtcp", "lsmod", "modprobe")


def check_atmtcp_output(output: str):
    """Parse and validate the Fuego atmtcp command test results."""
    return check_suite_output(
        output,
        expected_cases=EXPECTED_CASES,
        test_name="atmtcp",
    )


@pytest.fixture
def atmtcp_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    if not fuego_runner.run("modinfo atmtcp >/dev/null 2>&1").ok:
        pytest.skip("atmtcp kernel module is not available on the DUT")
    return fuego_runner


@pytest.fixture
def deployed_atmtcp(
    atmtcp_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.atmtcp.{uuid.uuid4().hex}"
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


def test_atmtcp(
    deployed_atmtcp: str,
    atmtcp_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego atmtcp command tests on the DUT."""
    initially_loaded = atmtcp_runner.run("lsmod | grep -q atmtcp").ok
    try:
        result = atmtcp_runner.run(
            f"sh {SCRIPT_NAME}",
            cwd=deployed_atmtcp,
            timeout=60.0,
        )
    finally:
        try:
            atmtcp_runner.run("killall atmtcp >/dev/null 2>&1 || true")
        finally:
            if not initially_loaded:
                atmtcp_runner.run(
                    "modprobe -r atmtcp >/dev/null 2>&1 || "
                    "rmmod atmtcp >/dev/null 2>&1 || true"
                )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_atmtcp_output(result.output)
    record_status_properties(record_property, results, prefix="atmtcp")
