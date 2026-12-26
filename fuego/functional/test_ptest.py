# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.ptest test."""
from __future__ import annotations

import os
import shlex
from typing import Any

import pytest

from fuego.helpers.fuego_suite import require_programs
from fuego.helpers.run import RemoteRunner

pytestmark = [pytest.mark.fuego, pytest.mark.functional]


def test_ptest(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run ptest-runner on the DUT and reject failing test markers."""
    require_programs(fuego_runner, ("ptest-runner",))
    selected = os.environ.get("FUEGO_PTEST_TESTS", "").split()
    command = "ptest-runner"
    if selected:
        command += " " + " ".join(shlex.quote(item) for item in selected)
    result = fuego_runner.run(command, timeout=900.0)
    assert result.ok, f"ptest-runner failed: {result.output}"
    failures = [
        line
        for line in result.output.splitlines()
        if line.startswith(("FAIL:", "ERROR:", "XFAIL:"))
    ]
    assert not failures, "ptest failures:\n" + "\n".join(failures)
    passed = sum(
        1
        for line in result.output.splitlines()
        if line.startswith(("PASS:", "XPASS:"))
    )
    skipped = sum(
        1 for line in result.output.splitlines() if line.startswith("SKIP:")
    )
    record_property("ptest_passed", passed)
    record_property("ptest_skipped", skipped)
