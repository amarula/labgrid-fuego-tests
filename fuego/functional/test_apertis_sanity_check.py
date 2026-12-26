# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.apertis_sanity_check test."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.fuego, pytest.mark.functional]
SKIP_REASON = (
    "Requires network access to the Apertis GitLab repository at build time "
    "and an Apertis target environment with systemd/dbus prerequisites."
)


def test_apertis_sanity_check() -> None:
    """Record why the Functional.apertis_sanity_check Fuego test is skipped."""
    pytest.skip(SKIP_REASON)
