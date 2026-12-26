# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.cmt test."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.fuego, pytest.mark.functional]
SKIP_REASON = (
    "Requires Renesas CMT hardware capability and the Fuego RENESAS board "
    "capability."
)


def test_cmt() -> None:
    """Record why the Functional.cmt Fuego test is skipped."""
    pytest.skip(SKIP_REASON)
