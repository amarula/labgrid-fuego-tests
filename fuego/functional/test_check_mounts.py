# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.check_mounts test."""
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

TEST_NAME = "Functional.check_mounts"
BASELINE_FILENAME = f"{TEST_NAME}-default-baseline-data.txt"
WARNING_HEADER = (
    "# Warning: baseline data saved automatically.\n"
    "# Please review this data, and remove this header if the data is correct."
)
SPECS = {
    "save_baseline": {},
    "default": {},
}


def mount_snapshot(runner: RemoteRunner) -> list[str]:
    """Return the DUT mount table as displayed by ``mount``."""
    result = runner.run("mount")
    if not result.ok:
        raise AssertionError(f"mount failed: {result.output}")
    return result.stdout_text.splitlines()


def mount_baseline_path(runner: RemoteRunner) -> str:
    """Return the persistent DUT baseline file path."""
    return f"{resolve_baseline_dir(runner)}/{BASELINE_FILENAME}"


def run_check_mounts(
    runner: RemoteRunner,
    *,
    save_baseline: bool = False,
) -> dict[str, str]:
    """Run one check_mounts mode against the persistent DUT baseline."""
    path = mount_baseline_path(runner)
    snapshot = "\n".join(mount_snapshot(runner))

    if save_baseline:
        write_baseline(runner, path, snapshot)
        output = (
            f"baseline file: {path} saved\n"
            "ok 1 compare system mounted points with baseline data\n"
        )
        check_ok_output(output, test_name="check_mounts")
        return {
            "baseline_file": path,
            "result": "ok 1 compare system mounted points with baseline data",
            "output": output,
        }

    baseline = read_baseline(runner, path)
    if baseline is None:
        write_baseline(runner, path, f"{WARNING_HEADER}\n{snapshot}")
        output = (
            f"baseline file: {path} saved\n"
            "not ok 1 compare system mounted filesystems with baseline data\n"
        )
        check_ok_output(output, test_name="check_mounts")
        return {"baseline_file": path, "result": "not ok", "output": output}

    if baseline == snapshot:
        output = (
            "no changes found between current mount points and baseline\n"
            "ok 1 compare system mounted filesystems with baseline data\n"
        )
        check_ok_output(output, test_name="check_mounts")
        return {
            "baseline_file": path,
            "result": (
                "ok 1 compare system mounted filesystems with baseline data"
            ),
            "output": output,
        }

    diff = format_diff(baseline, snapshot, path, "current-mounts")
    output = (
        "mounted filesystems are different from baseline\n"
        f"{diff}\n"
        "not ok 1 compare system mounted filesystems with baseline data\n"
    )
    check_ok_output(output, test_name="check_mounts")
    return {"baseline_file": path, "result": "not ok", "output": output}


@pytest.mark.parametrize(
    "spec_name",
    list(SPECS),
    ids=list(SPECS),
)
def test_check_mounts(
    spec_name: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego check_mounts default or save_baseline mode on the DUT."""
    result = run_check_mounts(
        fuego_runner,
        save_baseline=spec_name == "save_baseline",
    )
    record_property("check_mounts_spec", spec_name)
    record_property("check_mounts_baseline_file", result["baseline_file"])
    record_property("check_mounts_result", result["result"])
