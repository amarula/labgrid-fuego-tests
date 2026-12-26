# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.audio_playback_test test."""
from __future__ import annotations

import pytest

from fuego.helpers.fuego_suite import require_programs
from fuego.helpers.run import RemoteRunner

pytestmark = [pytest.mark.fuego, pytest.mark.functional]


def test_audio_playback_test(fuego_runner: RemoteRunner) -> None:
    """Skip when audio playback support is unavailable."""
    require_programs(fuego_runner, ("aplay",))
    pytest.skip(
        "audio playback requires board-farm transport and audio hardware"
    )
