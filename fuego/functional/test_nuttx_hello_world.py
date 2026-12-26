# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.nuttx_hello_world test."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.fuego, pytest.mark.functional]
SKIP_REASON = (
    "Requires a NuttX/Spresense board with the ttc board-control tool and "
    "kernel build workflow."
)


def test_nuttx_hello_world() -> None:
    """Record why the Functional.nuttx_hello_world Fuego test is skipped."""
    pytest.skip(SKIP_REASON)
