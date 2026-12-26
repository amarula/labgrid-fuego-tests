# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.nss test."""
from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest

from fuego.helpers.deploy import Deployer
from fuego.helpers.results import parse_status_results
from fuego.helpers.run import RemoteRunner

pytestmark = [pytest.mark.fuego, pytest.mark.functional]

EXPECTED_CASES = ("nss",)
_STATUS_PATTERN = r"^ -> (.*): TEST-(.*)$"


def check_nss_output(output: str) -> dict[str, str]:
    results = parse_status_results(
        output,
        pattern=_STATUS_PATTERN,
        case_prefix="",
        ok_token="PASS",
    )
    if set(results.cases) != set(EXPECTED_CASES) or results.cases.get("nss") != "PASS":
        raise AssertionError(f"nss test did not pass: {output}")
    return dict(results.cases)


@pytest.fixture
def nss_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    if not fuego_runner.run("command -v shlibsign").ok:
        pytest.skip("shlibsign is not installed on the DUT")
    return fuego_runner


@pytest.fixture
def nss_dir(nss_runner: RemoteRunner, fuego_deployer: Deployer) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.nss.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_nss(
    nss_dir: str,
    nss_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego NSS shlibsign usage check on the DUT."""
    command = (
        "shlibsign --help > shlibsign-usage.txt 2>&1; "
        "if grep -q 'Usage' shlibsign-usage.txt; then "
        "echo ' -> nss: TEST-PASS'; "
        "else echo ' -> nss: TEST-FAIL'; fi"
    )
    result = nss_runner.run(command, cwd=nss_dir, timeout=30.0)
    assert result.ok, f"nss command failed: {result.output}"
    cases = check_nss_output(result.output)
    record_property("nss_status", cases["nss"])
