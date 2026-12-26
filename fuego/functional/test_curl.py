# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.curl test."""
from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest

from fuego.helpers.deploy import Deployer
from fuego.helpers.results import (
    parse_status_results,
    record_status_properties,
    validate_expected_cases,
)
from fuego.helpers.run import RemoteRunner

pytestmark = [pytest.mark.fuego, pytest.mark.functional]

EXPECTED_CASES = tuple(f"test{index}" for index in range(1, 7))
_STATUS_PATTERN = r"^TEST-(\d+) (OK|FAILED)$"
CURL_SCRIPT = (
    "if curl -o test.html www.baidu.com > /dev/null; "
    "then echo 'TEST-1 OK'; else echo 'TEST-1 FAILED'; fi; "
    "if curl -i -r 0-1024 http://www.sina.com.cn -o sina_part1.html "
    "> /dev/null; then echo 'TEST-2 OK'; else echo 'TEST-2 FAILED'; fi; "
    "if curl -v www.baidu.com > /dev/null; "
    "then echo 'TEST-3 OK'; else echo 'TEST-3 FAILED'; fi; "
    "if curl -V > /dev/null; "
    "then echo 'TEST-4 OK'; else echo 'TEST-4 FAILED'; fi; "
    "if curl -y 30 www.baidu.com > /dev/null; "
    "then echo 'TEST-5 OK'; else echo 'TEST-5 FAILED'; fi; "
    "if curl -q www.baidu.com >/dev/null; "
    "then echo Enter && echo 'TEST-6 OK'; "
    "else echo 'TEST-6 FAILED'; fi"
)


def check_curl_output(output: str):
    """Parse and validate the Fuego curl test results."""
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
        raise AssertionError(f"curl test cases failed: {details}")
    return results


@pytest.fixture
def curl_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    if not fuego_runner.run("command -v curl").ok:
        pytest.skip("curl is not installed on the DUT")
    return fuego_runner


@pytest.fixture
def deployed_curl(
    curl_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.curl.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_curl(
    deployed_curl: str,
    curl_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego curl command tests on the DUT."""
    result = curl_runner.run(
        CURL_SCRIPT,
        cwd=deployed_curl,
        timeout=120.0,
    )
    results = check_curl_output(result.output)
    record_status_properties(record_property, results, prefix="curl")
