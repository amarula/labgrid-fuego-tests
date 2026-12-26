# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.module_init_tools test."""
from __future__ import annotations

import shlex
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_module_init_tools"
SCRIPT_NAME = "module-init-tools_test.sh"
EXPECTED_CASES = ("depmod", "insmod", "lsmod", "modinfo", "modprobe", "rmmod")
REQUIRED_PROGRAMS = (
    "depmod",
    "insmod",
    "lsmod",
    "modinfo",
    "modprobe",
    "rmmod",
)
SPECS = {
    "default": {"module": "uvesafb"},
    "ufs": {"module": "ufs"},
}


def check_module_init_tools_output(output: str):
    """Parse and validate the Fuego module-init-tools test results."""
    return check_suite_output(
        output,
        expected_cases=EXPECTED_CASES,
        test_name="module_init_tools",
    )


@pytest.fixture
def module_init_tools_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    return fuego_runner


@pytest.fixture
def deployed_module_init_tools(
    module_init_tools_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = (
        f"/tmp/fuego.Functional.module_init_tools.{uuid.uuid4().hex}"
    )
    deploy_command_suite(
        fuego_deployer,
        DATA_DIR,
        remote_dir,
        script_name=SCRIPT_NAME,
        board_lib=True,
        directories=("tests",),
    )
    try:
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


@pytest.mark.parametrize(
    ("spec_name", "spec"),
    list(SPECS.items()),
    ids=list(SPECS),
)
def test_module_init_tools(
    spec_name: str,
    spec: dict[str, str],
    deployed_module_init_tools: str,
    module_init_tools_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego module-init-tools tests for each configured module."""
    module = spec["module"]
    if not module_init_tools_runner.run(
        f"modinfo {shlex.quote(module)} >/dev/null 2>&1"
    ).ok:
        pytest.skip(f"{module} kernel module is not available on the DUT")
    result = module_init_tools_runner.run(
        f"sh {SCRIPT_NAME} {shlex.quote(module)}",
        cwd=deployed_module_init_tools,
        timeout=120.0,
    )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_module_init_tools_output(result.output)
    record_property("module_init_tools_spec", spec_name)
    record_property("module_init_tools_module", module)
    record_status_properties(record_property, results, prefix="module_init_tools")
