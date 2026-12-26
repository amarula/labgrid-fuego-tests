# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.bind test."""
from __future__ import annotations

import os
import platform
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_bind"
SCRIPT_NAME = 'bind_test.sh'
EXPECTED_CASES = ('chroot_chkconf', 'chroot_dig1', 'chroot_dig2', 'chroot_lport', 'chroot_pid', 'chroot_ps', 'chroot_rndc-confgen', 'chroot_syslog-ng', 'named_chkconf', 'named_chkzone1', 'named_chkzone2', 'named_dig1', 'named_dig2', 'named_lport', 'named_pidfile', 'named_ps', 'named_syslog', 'rndc-confgen')
REQUIRED_PROGRAMS = ('named-checkconf', 'dig', 'named', 'netstat', 'rndc-confgen', 'named-checkzone')


def check_bind_output(output: str):
    """Parse and validate the Fuego bind command test results."""
    return check_suite_output(
        output,
        expected_cases=EXPECTED_CASES,
        test_name='bind',
    )


@pytest.fixture
def bind_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    return fuego_runner


@pytest.fixture
def deployed_bind(
    bind_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.bind.{uuid.uuid4().hex}"
    deploy_command_suite(
        fuego_deployer,
        DATA_DIR,
        remote_dir,
        script_name=SCRIPT_NAME,
        board_lib=True,
        directories=('tests', 'data'),
    )
    try:
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_bind(
    deployed_bind: str,
    bind_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego bind command tests on the DUT."""
    target_arch = (
        os.environ.get("FUEGO_TARGET_ARCH", "").strip()
        or platform.machine()
    )
    result = bind_runner.run(
        f"sh {SCRIPT_NAME}",
        cwd=deployed_bind,
        timeout=120.0,
        env={
            "tst_bind_file": "246.168.192.in-addr.arpa.db",
            "test_target_conf": target_arch,
            "remotehost": "192.168.246.1",
        },
    )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_bind_output(result.output)
    record_status_properties(record_property, results, prefix='bind')
