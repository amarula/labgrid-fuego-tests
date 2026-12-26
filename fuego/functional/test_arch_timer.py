# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.arch_timer test."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.fuego, pytest.mark.functional]
SKIP_REASON = (
    "Requires ARCH_TIMER_NAME and ARCH_TIMER_ID board configuration for the "
    "timer interrupt check."
)


def test_arch_timer() -> None:
    """Record why the Functional.arch_timer Fuego test is skipped."""
    pytest.skip(SKIP_REASON)
