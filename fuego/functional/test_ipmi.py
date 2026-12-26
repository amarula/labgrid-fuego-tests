# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.ipmi test."""
from __future__ import annotations

import pytest

from fuego.helpers.fuego_suite import require_programs
from fuego.helpers.run import RemoteRunner

pytestmark = [pytest.mark.fuego, pytest.mark.functional]


def test_ipmi(fuego_runner: RemoteRunner) -> None:
    """Skip when IPMI helper or hardware support is unavailable."""
    require_programs(fuego_runner, ("openipmi-helper",))
    pytest.skip(
        "IPMI hardware tests require board-specific openipmi-helper assets"
    )
