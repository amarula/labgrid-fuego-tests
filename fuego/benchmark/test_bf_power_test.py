# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.BF_power_test test."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark]
SKIP_REASON = (
    "Requires board-farm power measurement support (lc/ebf client and "
    "power-measurement resource) and the stress workload."
)


def test_bf_power_test() -> None:
    """Record why the Benchmark.BF_power_test Fuego test is skipped."""
    pytest.skip(SKIP_REASON)
