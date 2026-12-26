# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.imagemagick test."""
from __future__ import annotations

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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_imagemagick"
SCRIPT_NAME = "run-tests.sh"
EXPECTED_CASES = tuple(f"test{index}" for index in range(1, 22))
REQUIRED_PROGRAMS = (
    "convert",
    "compare",
    "mogrify",
    "composite",
    "identify",
    "conjure",
    "montage",
    "stream",
)
_STATUS_PATTERN = r"^TEST-(\d+) (OK|FAIL)$"


def check_imagemagick_output(output: str):
    """Parse and validate the Fuego ImageMagick command test results."""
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
        raise AssertionError(f"imagemagick test cases failed: {details}")
    return results


@pytest.fixture
def imagemagick_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    return fuego_runner


@pytest.fixture
def deployed_imagemagick(
    imagemagick_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.imagemagick.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(
            DATA_DIR / SCRIPT_NAME,
            f"{remote_dir}/{SCRIPT_NAME}",
        )
        fuego_deployer.put_file(
            DATA_DIR / "incantation.msl",
            f"{remote_dir}/incantation.msl",
        )
        fuego_deployer.put_directory(
            DATA_DIR / "images",
            remote_dir,
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_imagemagick(
    deployed_imagemagick: str,
    imagemagick_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego ImageMagick command tests on the DUT."""
    result = imagemagick_runner.run(
        f"sh -v {SCRIPT_NAME}",
        cwd=deployed_imagemagick,
        timeout=180.0,
    )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_imagemagick_output(result.output)
    record_status_properties(record_property, results, prefix="imagemagick")
