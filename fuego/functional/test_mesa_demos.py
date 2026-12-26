# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.mesa_demos test."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.fuego, pytest.mark.functional]
SKIP_REASON = (
    "Fuego test definition is incomplete (fuego_test.sh contains only the "
    "FIXTHIS placeholder)."
)


def test_mesa_demos() -> None:
    """Record why the Functional.mesa_demos Fuego test is skipped."""
    pytest.skip(SKIP_REASON)
