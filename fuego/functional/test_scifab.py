# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.scifab test."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.fuego, pytest.mark.functional]
SKIP_REASON = (
    "Requires SCI_NAME board configuration and serial communication "
    "interface hardware."
)


def test_scifab() -> None:
    """Record why the Functional.scifab Fuego test is skipped."""
    pytest.skip(SKIP_REASON)
