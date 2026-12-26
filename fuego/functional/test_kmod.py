# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.kmod test."""
from __future__ import annotations

import shlex
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.deploy import Deployer
from fuego.helpers.fuego_suite import require_programs
from fuego.helpers.results import (
    parse_status_results,
    record_status_properties,
    validate_expected_cases,
)
from fuego.helpers.run import RemoteRunner

pytestmark = [pytest.mark.fuego, pytest.mark.functional]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_kmod"
SCRIPT_NAME = "run-tests.sh"
EXPECTED_CASES = tuple(f"test{index}" for index in range(1, 10))
REQUIRED_PROGRAMS = (
    "depmod",
    "insmod",
    "kmod",
    "lsmod",
    "modinfo",
    "modprobe",
    "rmmod",
)
_STATUS_PATTERN = r"^TEST-(\d+) (OK|FAILED)$"


def check_kmod_output(output: str):
    """Parse and validate the Fuego kmod command test results."""
    results = parse_status_results(
        output,
        pattern=_STATUS_PATTERN,
        case_prefix="test",
        ok_token="OK",
    )
    validate_expected_cases(results, EXPECTED_CASES)
    if results.failing_cases:
        details = ", ".join(
            f"{name}={status}"
            for name, status in results.failing_cases.items()
        )
        raise AssertionError(f"kmod test cases failed: {details}")
    return results


@pytest.fixture
def kmod_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    module_path = fuego_runner.run("modinfo -n rfcomm")
    path = module_path.stdout_text.strip() if module_path.ok else ""
    if (
        not path.endswith(".ko")
        or not fuego_runner.run(f"test -f {shlex.quote(path)}").ok
    ):
        pytest.skip("rfcomm is not a loadable kernel module file on the DUT")
    kernel_release = fuego_runner.run("uname -r")
    release = kernel_release.stdout_text.strip() if kernel_release.ok else ""
    if not release or not fuego_runner.run(
        f"test -w /lib/modules/{shlex.quote(release)}"
    ).ok:
        pytest.skip("DUT kernel modules directory is not writable")
    return fuego_runner


@pytest.fixture
def deployed_kmod(
    kmod_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.kmod.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(
            DATA_DIR / SCRIPT_NAME,
            f"{remote_dir}/{SCRIPT_NAME}",
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_kmod(
    deployed_kmod: str,
    kmod_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego kmod kernel module command tests on the DUT."""
    initially_loaded = kmod_runner.run("lsmod | grep -q rfcomm").ok
    try:
        result = kmod_runner.run(
            f"sh {SCRIPT_NAME}",
            cwd=deployed_kmod,
            timeout=90.0,
        )
    finally:
        if initially_loaded:
            kmod_runner.run("modprobe rfcomm >/dev/null 2>&1 || true")
        else:
            kmod_runner.run(
                "rmmod rfcomm.ko >/dev/null 2>&1 || "
                "rmmod rfcomm >/dev/null 2>&1 || true"
            )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_kmod_output(result.output)
    record_status_properties(record_property, results, prefix="kmod")
