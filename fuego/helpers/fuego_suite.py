# SPDX-License-Identifier: Apache-2.0
"""Helpers for migrated Fuego in-target shell command suites."""
from __future__ import annotations

import shlex
from collections.abc import Sequence
from pathlib import Path

import pytest

from fuego.helpers.results import (
    StatusResults,
    parse_status_results,
    validate_expected_cases,
)

SUITE_STATUS_PATTERN = r"^ -> (.*): TEST-(.*)$"


def check_suite_output(
    output: str,
    *,
    expected_cases: Sequence[str],
    test_name: str,
) -> StatusResults:
    """Parse and validate Fuego `` -> name: TEST-PASS/FAIL`` output."""
    results = parse_status_results(
        output,
        pattern=SUITE_STATUS_PATTERN,
        case_prefix="",
        ok_token="PASS",
    )
    validate_expected_cases(results, expected_cases)
    if results.failing_cases:
        details = ", ".join(
            f"{name}={status}"
            for name, status in results.failing_cases.items()
        )
        raise AssertionError(f"{test_name} test cases failed: {details}")
    return results


def require_programs(runner, programs: Sequence[str]) -> None:
    """Skip the current test when a required DUT program is missing."""
    for program in programs:
        result = runner.run(
            f"command -v {shlex.quote(program)} >/dev/null 2>&1"
        )
        if not result.ok:
            pytest.skip(f"{program} is not installed on the DUT")


def _cleanup_quietly(deployer, remote_dir: str) -> None:
    try:
        deployer.cleanup(remote_dir)
    except Exception:  # noqa: BLE001
        return


def deploy_command_suite(
    deployer,
    data_dir: str | Path,
    remote_dir: str,
    *,
    script_name: str,
    board_lib: bool = False,
    directories: Sequence[str] = (),
    files: Sequence[str] = (),
) -> None:
    """Deploy a Fuego command suite script and its supporting assets."""
    data_root = Path(data_dir)
    try:
        deployer.mkdir(remote_dir)
        deployer.put_file(
            data_root / script_name,
            f"{remote_dir}/{script_name}",
        )
        if board_lib:
            deployer.put_file(
                data_root / "fuego_board_function_lib.sh",
                f"{remote_dir}/fuego_board_function_lib.sh",
            )
        for directory in directories:
            deployer.put_directory(
                data_root / directory,
                f"{remote_dir}/{directory}",
            )
        for filename in files:
            deployer.put_file(
                data_root / filename,
                f"{remote_dir}/{filename}",
            )
    except Exception:
        _cleanup_quietly(deployer, remote_dir)
        raise
