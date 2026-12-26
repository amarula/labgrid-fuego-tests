# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.samba test."""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_samba"
SCRIPT_NAME = "samba_test.sh"
EXPECTED_CASES = (
    "samba01",
    "samba02",
    "samba03",
    "smbd04",
    "samba05",
    "samba06",
)
REQUIRED_PROGRAMS = ("samba", "expect", "smbclient", "sed")


def check_samba_output(output: str):
    """Parse and validate the Fuego samba command test results."""
    return check_suite_output(
        output,
        expected_cases=EXPECTED_CASES,
        test_name="samba",
    )


def detect_target_ip(runner: RemoteRunner) -> str:
    """Return the DUT IP address used by the Samba client tests."""
    configured = os.environ.get("FUEGO_SAMBA_TARGET_IP")
    if configured:
        return configured
    result = runner.run("ip -4 route get 1.1.1.1")
    if result.ok:
        match = re.search(r"\bsrc\s+(\S+)", result.stdout_text)
        if match:
            return match.group(1)
    result = runner.run("hostname -I")
    if result.ok and result.stdout_text.strip():
        return result.stdout_text.split()[0]
    raise AssertionError(f"unable to determine target IP: {result.output}")


@pytest.fixture
def samba_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    if shutil.which("expect") is None:
        pytest.skip("expect is not installed on the test host")
    return fuego_runner


@pytest.fixture
def deployed_samba(
    samba_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.samba.{uuid.uuid4().hex}"
    deploy_command_suite(
        fuego_deployer,
        DATA_DIR,
        remote_dir,
        script_name=SCRIPT_NAME,
        board_lib=True,
        directories=("data", "tests"),
    )
    try:
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_samba(
    deployed_samba: str,
    samba_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego Samba tests on the DUT and from the test host."""
    target_ip = detect_target_ip(samba_runner)
    host_ip = os.environ.get("FUEGO_SAMBA_HOST_IP", "127.0.0.1")
    env = {
        "test_target": target_ip,
        "test_host": host_ip,
    }
    service_file = "/tmp/fuego.Functional.samba.state"
    output = ""
    try:
        result = samba_runner.run(
            f"sh {SCRIPT_NAME}",
            cwd=deployed_samba,
            timeout=300.0,
            env=env,
        )
        output = result.output
        state = samba_runner.run(
            "sh tests/test_samba06.sh "
            f"{shlex.quote(host_ip)} {shlex.quote(target_ip)} "
            f"{shlex.quote(service_file)}",
            cwd=deployed_samba,
            timeout=120.0,
        )
        output += "\n" + state.output
        host_script = DATA_DIR / "tests" / "test_samba06_host.sh"
        completed = subprocess.run(
            ["sh", str(host_script), target_ip],
            capture_output=True,
            text=True,
            timeout=60.0,
            check=False,
        )
        output += "\n" + completed.stdout + completed.stderr
    finally:
        try:
            samba_runner.run(
                f"sh tests/restore_target.sh {shlex.quote(service_file)}",
                cwd=deployed_samba,
                timeout=60.0,
            )
        finally:
            samba_runner.remove(service_file)

    results = check_samba_output(output)
    record_status_properties(record_property, results, prefix="samba")
