# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.reboot test."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark]
SKIP_REASON = (
    "Requires board reboot control and a persistent target directory; "
    "reboot tests are disabled by default."
)


def test_reboot() -> None:
    """Record why the Benchmark.reboot Fuego test is skipped."""
    pytest.skip(SKIP_REASON)
