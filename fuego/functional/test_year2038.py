# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.year2038 test."""
from __future__ import annotations

import shlex
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.deploy import Deployer
from fuego.helpers.parser import count_matches
from fuego.helpers.run import RemoteRunner

pytestmark = [pytest.mark.fuego, pytest.mark.functional]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_year2038"
SCRIPT_NAME = "year2038-test.pl"


def check_year2038_output(output: str) -> int:
    """Reproduce the Fuego check that limits ``1901`` occurrences to one."""
    matches = count_matches(output, "1901")
    if matches > 1:
        raise AssertionError(
            f"Unexpected 1901 dates in year2038 output: {matches} matches"
        )
    return matches


@pytest.fixture
def year2038_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    if not fuego_runner.run("command -v perl").ok:
        pytest.skip("perl is not installed on the DUT")
    return fuego_runner


@pytest.fixture
def deployed_year2038(
    year2038_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.year2038.{uuid.uuid4().hex}"
    remote_script = f"{remote_dir}/{SCRIPT_NAME}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(DATA_DIR / SCRIPT_NAME, remote_script)
        year2038_runner.run_check(f"chmod +x {shlex.quote(remote_script)}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_year2038(
    deployed_year2038: str,
    year2038_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego year2038 perl time-conversion check on the DUT."""
    result = year2038_runner.run(
        f"./{SCRIPT_NAME}",
        cwd=deployed_year2038,
        timeout=30.0,
    )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    matches = check_year2038_output(result.output)
    record_property("year2038_1901_matches", matches)
    record_property(
        "year2038_output_lines",
        len([line for line in result.output.splitlines() if line.strip()]),
    )
