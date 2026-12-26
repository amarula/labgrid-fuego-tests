# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.hciattach test."""
from __future__ import annotations

from typing import Any

import pytest

from fuego.helpers.fuego_suite import require_programs
from fuego.helpers.run import RemoteRunner

pytestmark = [pytest.mark.fuego, pytest.mark.functional]


def test_hciattach(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the hciattach listing test on the DUT."""
    require_programs(fuego_runner, ("hciattach",))
    result = fuego_runner.run(
        "if hciattach -l; then echo 'TEST-1 OK'; "
        "else echo 'TEST-1 FAILED'; fi",
        timeout=60.0,
    )
    assert result.ok, f"hciattach test failed: {result.output}"
    assert "TEST-1 OK" in result.output
    assert "TEST-1 FAILED" not in result.output
    record_property("hciattach_output", result.output)
