# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.nuttx_prime_power test."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark]
SKIP_REASON = (
    "Requires a NuttX/Spresense board with the ttc board-control tool and "
    "kernel build workflow."
)


def test_nuttx_prime_power() -> None:
    """Record why the Benchmark.nuttx_prime_power Fuego test is skipped."""
    pytest.skip(SKIP_REASON)
