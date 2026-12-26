# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.filesystem_compare test."""
from __future__ import annotations

from typing import Any

import pytest

from fuego.helpers.baselines import (
    check_ok_output,
    format_diff,
    read_baseline,
    write_baseline,
)
from fuego.helpers.run import RemoteRunner
from fuego.helpers.target import resolve_baseline_dir

pytestmark = [pytest.mark.fuego, pytest.mark.functional]

TEST_NAME = "Functional.filesystem_compare"
BASELINE_FILENAME = f"{TEST_NAME}-baseline-data.txt"
SPECS = {
    "save_baseline": {},
    "default": {},
}


def filesystem_snapshot(runner: RemoteRunner) -> str:
    """Return the DUT ``ls -l /bin`` snapshot."""
    result = runner.run("ls -l /bin")
    if not result.ok:
        raise AssertionError(f"ls -l /bin failed: {result.output}")
    return result.stdout_text.rstrip("\n")


def filesystem_baseline_path(runner: RemoteRunner) -> str:
    """Return the persistent DUT baseline file path."""
    return f"{resolve_baseline_dir(runner)}/{BASELINE_FILENAME}"


def run_filesystem_compare(
    runner: RemoteRunner,
    *,
    save_baseline: bool = False,
) -> dict[str, str]:
    """Run one filesystem_compare mode against the persistent DUT baseline."""
    path = filesystem_baseline_path(runner)
    snapshot = filesystem_snapshot(runner)

    if save_baseline:
        write_baseline(runner, path, snapshot)
        output = (
            f"baseline file: {path} saved\n"
            "ok 1 compare /bin contents and permissions baseline saved\n"
        )
        check_ok_output(output, test_name="filesystem_compare")
        return {
            "baseline_file": path,
            "result": (
                "ok 1 compare /bin contents and permissions baseline saved"
            ),
            "output": output,
        }

    baseline = read_baseline(runner, path)
    if baseline is None:
        raise AssertionError(
            f"Missing baseline results file: {path}. "
            "Run the save_baseline spec first."
        )

    if baseline == snapshot:
        output = (
            "no changes found between current filesystem and baseline\n"
            "ok 1 compare /bin contents and permissions\n"
        )
        check_ok_output(output, test_name="filesystem_compare")
        return {
            "baseline_file": path,
            "result": "ok 1 compare /bin contents and permissions",
            "output": output,
        }

    diff = format_diff(baseline, snapshot, path, "current-bin-listing")
    output = (
        "Checking for differences in filesystem data\n"
        f"{diff}\n"
        "no baseline match\n"
    )
    check_ok_output(output, test_name="filesystem_compare")
    return {"baseline_file": path, "result": "mismatch", "output": output}


@pytest.mark.parametrize(
    "spec_name",
    list(SPECS),
    ids=list(SPECS),
)
def test_filesystem_compare(
    spec_name: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego filesystem_compare save_baseline or default mode."""
    result = run_filesystem_compare(
        fuego_runner,
        save_baseline=spec_name == "save_baseline",
    )
    record_property("filesystem_compare_spec", spec_name)
    record_property(
        "filesystem_compare_baseline_file",
        result["baseline_file"],
    )
    record_property("filesystem_compare_result", result["result"])
